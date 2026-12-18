"""标注图绘制与中文字体降级（FR-2.4、C-5、NFR-6.2）。

要点：
1. 在原图副本上绘制矩形框 + "类别名 置信度"标签；
2. 中文使用随工程交付的本地字体，缺失时降级为英文类别码（不报错）；
3. 输出到 storage/annotated/{record_id}/{seq}.jpg，与返回结构中的中文类别解耦。
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from app.core.config import BACKEND_DIR, settings
from app.core.constants import HazardCategory
from app.core.logging import log_event

# 字体候选：优先随工程交付的中文字体，其次系统字体
_FONT_CANDIDATES = [
    BACKEND_DIR / "assets" / "fonts" / "SourceHanSansCN-Regular.otf",
    Path("C:/Windows/Fonts/simhei.ttf"),
    Path("C:/Windows/Fonts/msyh.ttc"),
    Path("C:/Windows/Fonts/simsun.ttc"),
]

# 中文类别 -> 英文降级码（字体缺失时使用）
_EN_FALLBACK = {
    HazardCategory.TRASH.value: "TRASH",
    HazardCategory.BANK_DAMAGE.value: "BANK_DAMAGE",
    HazardCategory.OUTFALL.value: "OUTFALL",
    HazardCategory.ILLEGAL_STACK.value: "ILLEGAL_STACK",
    HazardCategory.ILLEGAL_BUILD.value: "ILLEGAL_BUILD",
}

# 五类固定配色（RGB）
_COLORS = {
    HazardCategory.TRASH.value: (0, 123, 255),
    HazardCategory.BANK_DAMAGE.value: (255, 128, 0),
    HazardCategory.OUTFALL.value: (220, 20, 60),
    HazardCategory.ILLEGAL_STACK.value: (128, 0, 128),
    HazardCategory.ILLEGAL_BUILD.value: (0, 150, 90),
}

_font_warned = False


def _load_font(size: int = 22) -> Optional[ImageFont.FreeTypeFont]:
    """加载中文字体；全部缺失时返回 None 并只告警一次。"""
    global _font_warned
    for path in _FONT_CANDIDATES:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    if not _font_warned:
        log_event("font_missing", "中文字体缺失，标注图标签降级为英文类别码")
        _font_warned = True
    return None


def render(
    image_path: str,
    targets: Iterable,
    record_id: str,
    seq: int,
) -> str:
    """绘制标注图并返回相对路径。

    输入：原图路径、目标列表（含 bbox/category/confidence）、记录标识、序号
    输出：标注图相对路径（相对工程根目录）
    业务含义：让网格员"一眼看到 AI 框了什么"，是结果页的核心可视化资产。
    """
    source = Path(image_path)
    out_dir = settings.storage.annotated / record_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{seq}.jpg"

    image = Image.open(source).convert("RGB")
    draw = ImageDraw.Draw(image)
    font = _load_font(22)

    for target in targets:
        bbox = list(getattr(target, "bbox", []) or [])
        if len(bbox) < 4:
            continue
        x1, y1, x2, y2 = [float(v) for v in bbox[:4]]
        category = getattr(target, "category", "") or ""
        confidence = float(getattr(target, "confidence", 0))
        color = _COLORS.get(category, (255, 0, 0))
        draw.rectangle([x1, y1, x2, y2], outline=color, width=3)
        label = f"{category} {confidence:.2f}" if font else f"{_EN_FALLBACK.get(category, 'OBJ')} {confidence:.2f}"
        text_y = max(0, y1 - 26)
        if font:
            draw.text((x1 + 2, text_y), label, fill=color, font=font)
        else:
            draw.text((x1 + 2, text_y), label, fill=color)

    image.save(out_path, "JPEG", quality=88)
    return str(out_path.relative_to(settings.storage.root.parent)).replace("\\", "/")


def placeholder_path() -> str:
    """返回缺失照片时使用的占位图路径（不存在则现场生成）。"""
    path = settings.storage.placeholder_image
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        image = Image.new("RGB", (640, 360), (235, 238, 242))
        draw = ImageDraw.Draw(image)
        font = _load_font(28)
        text = "照片缺失 / PHOTO MISSING"
        if font:
            draw.text((150, 160), text, fill=(120, 128, 140), font=font)
        else:
            draw.text((150, 160), text, fill=(120, 128, 140))
        image.save(path, "JPEG", quality=85)
    return str(path)