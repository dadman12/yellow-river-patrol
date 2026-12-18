"""识别实现选择工厂（NFR-5.1、D-4）。

模式：
- VISION_PROVIDER=mock：模拟实现（离线演示保底）；
- VISION_PROVIDER=yolo：强制真实 YOLO（权重需为五类微调权重）；
- VISION_PROVIDER=vlm：仅多模态大模型 API；
- VISION_PROVIDER=hybrid：YOLO/mock + 大模型复核（推荐，API 结果更贴近语义）；
- VISION_PROVIDER=auto：配置了 VLM 时自动 hybrid；否则有五类权重用 YOLO，
  没有则回落 mock（避免“模型正常但结论为空”）。

说明：COCO 通用权重无法识别五类隐患，auto 会识别权重类别数并跳过它。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Dict, Optional

from app.core.config import settings
from app.core.logging import log_event
from app.tools.vision.base import VisionProvider
from app.tools.vision.mock import MockDetector

_providers: Dict[str, VisionProvider] = {}
_VALID_MODES = {"yolo", "vlm", "hybrid", "mock", "auto"}
# 使用可重入锁：get_vision_provider 持锁期间会调用 _weight_info（同锁）
_lock = threading.RLock()
_weight_class_count: Optional[int] = None
_weight_names: Dict[int, str] = {}
_weight_checked = False
# 运行时切换的识别模式：不要求改 .env，持久化到 storage/vision_mode.json
_mode_override: Optional[str] = None
_mode_loaded = False
_MODE_FILE = settings.storage.root / "vision_mode.json"


def _weight_path() -> Path:
    """基础识别权重：固定优先使用垃圾识别权重 trash_yolo11.pt。

    业务约定（2026-11-22）：垃圾识别模型作为基础识别能力，
    五类权重 hazard_yolo11.pt 仅在垃圾权重缺失时兜底；
    两者都不存在时回退到 .env 配置（默认 yolo11n.pt，仅作应急）。
    """
    project_root = settings.storage.root.parent
    for candidate in (
        project_root / "backend" / "models" / "trash_yolo11.pt",
        project_root / "backend" / "models" / "hazard_yolo11.pt",
    ):
        if candidate.exists():
            return candidate
    return settings.resolve_path(settings.vision.model_path)


def _weight_info() -> int:
    """读取本地权重的类别数（不推理）；失败返回 -1，只探测一次。"""
    global _weight_class_count, _weight_checked, _weight_names
    if _weight_checked:
        return _weight_class_count if _weight_class_count is not None else -1
    with _lock:
        if _weight_checked:
            return _weight_class_count if _weight_class_count is not None else -1
        _weight_checked = True
        try:
            import ultralytics  # noqa: F401
            from ultralytics import YOLO
        except Exception:
            _weight_class_count = -1
            return -1

        weight = _weight_path()
        if not Path(weight).exists():
            _weight_class_count = -1
            return -1
        try:
            model = YOLO(str(weight))
            names = getattr(model, "names", {}) or {}
            _weight_names = {int(key): str(value) for key, value in names.items()}
            _weight_class_count = len(names)
        except Exception as exc:
            log_event("weight_probe_failed", f"权重探测失败：{exc}")
            _weight_class_count = -1
        return _weight_class_count if _weight_class_count is not None else -1


def _custom_weight_available() -> bool:
    """权重是否包含业务类别（支持单类 trash 或完整五类）。"""
    _weight_info()
    business = {
        "trash",
        "damaged_bank",
        "sewage_outlet",
        "illegal_stack",
        "illegal_build",
        "河道漂浮垃圾",
        "堤岸破损",
        "排污口",
        "岸边违规堆物",
        "河道违建",
    }
    normalized = {
        str(value).strip().lower().replace(" ", "_").replace("-", "_")
        for value in _weight_names.values()
    }
    return bool(normalized & business)


def _vlm_ready() -> bool:
    """多模态 API 是否配置齐全（不发起请求）。"""
    try:
        from app.tools.vision.vlm import VlmDetector

        return VlmDetector().is_ready()
    except Exception:
        return False


def _load_persisted_mode() -> Optional[str]:
    """读取上次运行时选择的识别方式（storage/vision_mode.json）。"""
    try:
        if _MODE_FILE.exists():
            data = json.loads(_MODE_FILE.read_text(encoding="utf-8"))
            mode = str(data.get("mode", "")).strip().lower()
            if mode in {"yolo", "vlm", "hybrid", "mock"}:
                return mode
    except Exception:
        pass
    return None


def _effective_mode() -> str:
    """运行时覆盖优先，其次使用 .env 的 VISION_PROVIDER。"""
    global _mode_override, _mode_loaded
    if not _mode_loaded:
        _mode_override = _load_persisted_mode()
        _mode_loaded = True
    return (_mode_override or settings.vision.provider).strip().lower()


def set_vision_mode(mode: str) -> VisionProvider:
    """运行时切换识别方式，不修改 .env；选择持久化到 storage/vision_mode.json。"""
    global _mode_override, _mode_loaded

    normalized = (mode or "").strip().lower()
    if normalized not in {"yolo", "vlm", "hybrid", "mock"}:
        raise ValueError("识别方式只能是 yolo、vlm、hybrid 或 mock")

    if normalized == "yolo" and not _custom_weight_available():
        raise ValueError("未找到可用的 YOLO 业务权重，请放入 backend/models/trash_yolo11.pt")
    if normalized == "vlm" and not _vlm_ready():
        raise ValueError("VLM 配置不完整，请检查 backend/.env 中的 VLM_BASE_URL / VLM_API_KEY / VLM_MODEL")
    if normalized == "hybrid" and not (_custom_weight_available() and _vlm_ready()):
        raise ValueError("hybrid 需要 YOLO 业务权重与 VLM 配置同时可用")

    with _lock:
        _mode_override = normalized
        _mode_loaded = True
        # 只切换「默认方式」，各方式的实例继续保留，便于并发请求各自使用不同模型
        try:
            _MODE_FILE.parent.mkdir(parents=True, exist_ok=True)
            _MODE_FILE.write_text(
                json.dumps({"mode": normalized}, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            log_event("vision_mode_persist_failed", f"识别方式持久化失败：{exc}")

    provider = get_vision_provider()
    log_event(
        "vision_mode_changed",
        f"识别方式切换为 {normalized}",
        mode=normalized,
        provider=getattr(provider, "provider_name", ""),
    )
    return provider


def vision_options() -> dict:
    """返回可切换的识别方式及可用状态，供前端下拉框展示。"""
    weight_available = _custom_weight_available()
    vlm_ready = _vlm_ready()
    class_count = _weight_info()
    provider = get_vision_provider()

    return {
        "current": _effective_mode(),
        "provider": getattr(provider, "provider_name", "unknown"),
        "options": [
            {
                "mode": "yolo",
                "label": "基础模型（垃圾识别）",
                "available": weight_available,
                "note": (
                    f"垃圾识别权重 {class_count} 类（trash）"
                    if weight_available and class_count <= 1
                    else (f"本地权重 {class_count} 类" if weight_available else "未找到业务权重")
                ),
            },
            {
                "mode": "vlm",
                "label": "AI 识别",
                "available": vlm_ready,
                "note": "多模态大模型 API" if vlm_ready else "未配置 VLM",
            },
            {
                "mode": "hybrid",
                "label": "混合识别",
                "available": weight_available and vlm_ready,
                "note": "YOLO 出框 + AI 复核" if (weight_available and vlm_ready) else "需同时具备 YOLO 与 VLM",
            },
            {
                "mode": "mock",
                "label": "演示识别",
                "available": True,
                "note": "不调用外部模型",
            },
        ],
        "weight_class_count": class_count,
        "weight_names": list(_weight_names.values()),
        "vlm_configured": vlm_ready,
    }


def _build_hybrid() -> VisionProvider:
    """构建 hybrid：基础识别 + 大模型复核。"""
    from app.tools.vision.vlm import HybridDetector, VlmDetector

    if _custom_weight_available():
        from app.tools.vision.detector import YoloDetector

        primary: VisionProvider = YoloDetector()
    else:
        primary = MockDetector()
    return HybridDetector(primary, VlmDetector())


def _build_provider(mode: str) -> VisionProvider:
    """按指定方式构建识别实例（不做缓存）。"""
    if mode == "mock":
        return MockDetector()
    if mode == "yolo":
        from app.tools.vision.detector import YoloDetector

        return YoloDetector()
    if mode == "vlm":
        from app.tools.vision.vlm import VlmDetector

        return VlmDetector()
    if mode == "hybrid":
        log_event("vision_mode", "已启用 hybrid：基础识别 + 多模态大模型复核")
        return _build_hybrid()

    # auto：有 VLM 走 hybrid，有业务权重走 YOLO，否则回落 mock
    if _vlm_ready():
        log_event("vision_mode", "auto 检测到多模态 API，启用 hybrid 模式")
        return _build_hybrid()
    if _custom_weight_available():
        from app.tools.vision.detector import YoloDetector

        return YoloDetector()

    class_count = _weight_info()
    reason = (
        "未检测到 ultralytics 或本地权重"
        if class_count < 0
        else f"本地权重为 {class_count} 类通用权重，非五类隐患权重"
    )
    log_event(
        "vision_fallback",
        f"{reason}，自动使用 mock 识别；可配置 VLM_API_KEY 或替换五类权重",
    )
    return MockDetector()


def get_vision_provider(mode: Optional[str] = None) -> VisionProvider:
    """返回指定方式的识别实现；不传 mode 时使用当前默认方式。

    每种方式独立缓存，因此多个模型可在同一进程内并存，
    并发请求各用各的模型，不会互相覆盖（这是「多模型同时分析不冲突」的前提）。
    """
    target = (mode or "").strip().lower()
    if target not in _VALID_MODES:
        target = _effective_mode()

    with _lock:
        cached = _providers.get(target)
        if cached is not None:
            return cached
        provider = _build_provider(target)
        _providers[target] = provider
        return provider


def provider_info() -> dict:
    """返回能力信息，供 /api/v1/meta 展示（NFR-4.4）。"""
    provider = get_vision_provider()
    name = getattr(provider, "provider_name", "unknown")
    class_count = _weight_info()
    vlm_ready = _vlm_ready()
    note = ""

    if name == "mock":
        note = (
            "未找到五类微调权重且未配置多模态 API，当前为 mock 演示识别，结果需人工复核"
            if not vlm_ready
            else "mock 演示识别与大模型复核均未生效，请检查 VLM 配置"
        )
    elif name == "hybrid":
        note = "已启用基础识别 + 多模态大模型复核，结果仍需人工复核"
    elif name == "vlm":
        note = "使用多模态大模型识别，结果需人工复核"

    return {
        "ready": bool(provider.is_ready()),
        "provider": name,
        "threshold": settings.vision.conf_threshold,
        "mode": _effective_mode(),
        "weight_class_count": class_count,
        "weight_names": list(_weight_names.values()),
        "vlm_configured": vlm_ready,
        "note": note,
    }