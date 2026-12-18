"""多模态大模型识别（OpenAI 兼容视觉 API）。

适用厂商（均提供 OpenAI 兼容 chat/completions）：
- 通义千问：https://dashscope.aliyuncs.com/compatible-mode/v1
- 火山方舟（豆包）：https://ark.cn-beijing.volces.com/api/v3
- OpenAI：https://api.openai.com/v1
- 其他兼容网关

配置（环境变量）：
    VLM_ENABLED=true
    VLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
    VLM_API_KEY=sk-xxxx
    VLM_MODEL=qwen-vl-plus

模式：
    VISION_PROVIDER=vlm      仅大模型识别
    VISION_PROVIDER=hybrid   基础 YOLO/mock + 大模型复核（推荐）
    VISION_PROVIDER=auto     配置了 VLM 时自动启用 hybrid

安全：API Key 只从环境变量读取，不写入代码、不打印日志。
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.core.constants import HazardCategory
from app.core.logging import log_event
from app.models.entities import PhotoDetection, Target
from app.tools.vision import annotate
from app.tools.vision.base import VisionProvider

# 英文 code ↔ 中文类别
CATEGORY_LABELS = {
    "trash": HazardCategory.TRASH.value,
    "damaged_bank": HazardCategory.BANK_DAMAGE.value,
    "sewage_outlet": HazardCategory.OUTFALL.value,
    "illegal_stack": HazardCategory.ILLEGAL_STACK.value,
    "illegal_build": HazardCategory.ILLEGAL_BUILD.value,
}
CATEGORY_ORDER = list(CATEGORY_LABELS.keys())

# 中英文别名，兼容模型输出差异
ALIASES: Dict[str, str] = {
    "trash": "trash",
    "garbage": "trash",
    "litter": "trash",
    "waste": "trash",
    "floating_waste": "trash",
    "floating_trash": "trash",
    "漂浮垃圾": "trash",
    "河道漂浮垃圾": "trash",
    "垃圾": "trash",
    "damaged_bank": "damaged_bank",
    "bank_damage": "damaged_bank",
    "damaged": "damaged_bank",
    "erosion": "damaged_bank",
    "crack": "damaged_bank",
    "堤岸破损": "damaged_bank",
    "岸坡破损": "damaged_bank",
    "sewage_outlet": "sewage_outlet",
    "outfall": "sewage_outlet",
    "sewage": "sewage_outlet",
    "drain": "sewage_outlet",
    "pipe": "sewage_outlet",
    "排污口": "sewage_outlet",
    "illegal_stack": "illegal_stack",
    "stack": "illegal_stack",
    "pile": "illegal_stack",
    "debris": "illegal_stack",
    "违规堆物": "illegal_stack",
    "岸边违规堆物": "illegal_stack",
    "illegal_build": "illegal_build",
    "building": "illegal_build",
    "construction": "illegal_build",
    "违规搭建": "illegal_build",
    "违建": "illegal_build",
    "河道违建": "illegal_build",
}

PROMPT = """你是宁夏黄河河道生态巡检助手。请只判断图片中是否存在以下五类隐患：
trash（河道水面漂浮垃圾，以及岸线、滩地、草地上散落的塑料瓶、塑料袋、泡沫、纸屑等垃圾）、
damaged_bank（堤岸破损）、sewage_outlet（排污口）、
illegal_stack（岸边违规堆物）、illegal_build（河道违建）。

仅输出 JSON，不要解释，不要 markdown：
{"hazards":[{"category":"trash","confidence":0.85,"bbox":[x1,y1,x2,y2],"note":"判断依据"}]}

要求：
1. category 只能取上述五个英文 code；
2. confidence 为 0～1；
3. bbox 为原图像素坐标，无法准确定位时可省略；
4. 没有隐患返回 {"hazards":[]}；
5. 不要臆造不存在的目标；
6. 禁止输出 obstruction、person、boat、rock、water 等五类之外的类别；
7. 若不确定或目标不属于这五类，必须返回空数组，不要猜测；
8. 请列出画面中所有可见的隐患目标，不要只返回置信度最高的一个；同类多个目标分别列出。"""


def _normalize_category(raw: str) -> Optional[str]:
    """把模型返回的类别名归一到五类 code。"""
    name = (raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    if name in ALIASES:
        return ALIASES[name]
    for alias, code in ALIASES.items():
        if alias and alias in name:
            return code
    return None


def _extract_json(content: str) -> Dict[str, Any]:
    """从模型输出中提取第一个 JSON 对象。"""
    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        raise ValueError("模型未返回 JSON")
    return json.loads(match.group(0))


def _image_mime(path: Path) -> str:
    return "image/png" if path.suffix.lower() == ".png" else "image/jpeg"


class VlmDetector:
    """OpenAI 兼容的多模态大模型识别实现。"""

    provider_name = "vlm"

    def is_ready(self) -> bool:
        vision = settings.vision
        return bool(
            vision.vlm_enabled
            and vision.vlm_api_key.strip()
            and vision.vlm_base_url.strip()
            and vision.vlm_model.strip()
        )

    def _endpoint(self) -> str:
        base = settings.vision.vlm_base_url.strip().rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return f"{base}/chat/completions"

    def detect_photo(self, image_path: str, record_id: str, seq: int) -> PhotoDetection:
        """调用大模型识别单张照片，并生成标注图。"""
        path = Path(image_path)
        try:
            from PIL import Image

            with Image.open(path) as image:
                width, height = image.size
        except Exception as exc:
            return PhotoDetection(
                photo_id=f"ph_{seq}",
                image_path=str(path),
                parse_status="failed",
                parse_note=f"图片无法读取：{exc}",
            )

        if not self.is_ready():
            return PhotoDetection(
                photo_id=f"ph_{seq}",
                image_path=str(path),
                width=width,
                height=height,
                parse_status="failed",
                parse_note="未配置 VLM（VLM_ENABLED / VLM_BASE_URL / VLM_API_KEY / VLM_MODEL）",
            )

        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        vision = settings.vision

        payload = {
            "model": vision.vlm_model,
            "temperature": 0,
            "max_tokens": 900,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{_image_mime(path)};base64,{encoded}"},
                        },
                    ],
                }
            ],
        }

        try:
            with httpx.Client(timeout=vision.vlm_timeout) as client:
                response = client.post(
                    self._endpoint(),
                    headers={
                        "Authorization": f"Bearer {vision.vlm_api_key.strip()}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()

            content = body["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    item.get("text", "") for item in content if isinstance(item, dict)
                )
            data = _extract_json(str(content))
        except Exception as exc:
            log_event("vlm_failed", f"大模型识别失败：{exc}")
            return PhotoDetection(
                photo_id=f"ph_{seq}",
                image_path=str(path),
                width=width,
                height=height,
                parse_status="failed",
                parse_note=f"大模型识别失败：{exc}",
            )

        targets: List[Target] = []
        seen: set[tuple] = set()

        for item in (data.get("hazards") or [])[: vision.vlm_max_targets]:
            if not isinstance(item, dict):
                continue
            code = _normalize_category(str(item.get("category", "")))
            if not code:
                continue

            confidence = max(0.0, min(1.0, float(item.get("confidence", 0.6) or 0.6)))
            raw_bbox = item.get("bbox")
            bbox = [0.0, 0.0, float(width), float(height)]
            area_ratio = 0.15

            if isinstance(raw_bbox, list) and len(raw_bbox) == 4:
                values = [float(value) for value in raw_bbox]
                if all(0.0 <= value <= 1.0 for value in values):
                    values = [
                        values[0] * width,
                        values[1] * height,
                        values[2] * width,
                        values[3] * height,
                    ]
                if values[2] > values[0] and values[3] > values[1]:
                    bbox = values
                    area = (values[2] - values[0]) * (values[3] - values[1])
                    area_ratio = round(min(max(area / float(width * height), 0.01), 1.0), 3)

            # 同一类别允许多个目标；按类别 + 坐标去重
            key = (
                code,
                round(float(bbox[0])),
                round(float(bbox[1])),
                round(float(bbox[2])),
                round(float(bbox[3])),
            )
            if key in seen:
                continue
            seen.add(key)

            targets.append(
                Target(
                    class_id=CATEGORY_ORDER.index(code),
                    category=CATEGORY_LABELS[code],
                    confidence=round(confidence, 2),
                    bbox=[round(value, 1) for value in bbox],
                    area_ratio=area_ratio,
                )
            )

        try:
            annotated_path = annotate.render(str(path), targets, record_id, seq)
        except Exception:
            annotated_path = ""

        return PhotoDetection(
            photo_id=f"ph_{seq}",
            image_path=str(path),
            annotated_path=annotated_path,
            width=width,
            height=height,
            parse_status="ok",
            parse_note="vlm",
            targets=targets,
        )


class HybridDetector:
    """基础识别 + 大模型复核。

    策略：
    - 基础实现为 mock 时，直接以大模型结果为准（成功即返回，含“无隐患”）；
    - 基础实现为 YOLO 时，目标为空或最高置信度低于阈值才调用大模型；
    - 大模型失败时回退基础结果，不阻断链路。
    """

    provider_name = "hybrid"

    def __init__(self, primary: VisionProvider, vlm: VlmDetector):
        self.primary = primary
        self.vlm = vlm

    def is_ready(self) -> bool:
        return bool(self.primary.is_ready() or self.vlm.is_ready())

    def detect_photo(self, image_path: str, record_id: str, seq: int) -> PhotoDetection:
        base = self.primary.detect_photo(image_path, record_id, seq)
        base_name = getattr(self.primary, "provider_name", "")
        max_conf = max((float(item.confidence) for item in base.targets), default=0.0)

        need_vlm = base_name == "mock" or not base.targets
        if not need_vlm and max_conf < settings.vision.vlm_trigger_confidence:
            need_vlm = True

        if not need_vlm:
            return base

        review = self.vlm.detect_photo(image_path, record_id, seq)
        if review.parse_status == "ok":
            if base_name != "mock" and review.targets:
                review.parse_note = "hybrid:yolo+vlm"
            return review
        return base