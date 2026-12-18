"""配置中心（对应 NFR-5.1、NFR-5.3）。

设计要点：
1. 全部可调参数集中在此，业务代码不得散落魔法数字；
2. 支持环境变量覆盖，便于比赛现场临时调参（如降低 imgsz 提速）；
3. 优先读取 `backend/.env`（若存在），不依赖第三方 dotenv 库。

输入：环境变量 / .env 文件
输出：全局只读配置对象 `settings`
业务含义：识别阈值、分级阈值、超时预算、存储路径等运行策略的唯一来源。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

# backend/ 目录；core/config.py -> app/core -> app -> backend
BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


def _load_dotenv() -> None:
    """读取 backend/.env 并注入环境变量（已存在的环境变量不覆盖）。"""
    env_file = BACKEND_DIR / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def _str(key: str, default: str) -> str:
    return os.environ.get(key, default)


def _float(key: str, default: float) -> float:
    try:
        return float(os.environ.get(key, default))
    except (TypeError, ValueError):
        return default


def _int(key: str, default: int) -> int:
    try:
        return int(os.environ.get(key, default))
    except (TypeError, ValueError):
        return default


def _bool(key: str, default: bool) -> bool:
    raw = os.environ.get(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class VisionConfig:
    """视觉识别配置（FR-2.1、FR-3.3、NFR-1.1）。"""

    provider: str = _str("VISION_PROVIDER", "auto")
    model_path: str = _str("VISION_MODEL_PATH", "backend/models/yolo11n.pt")
    conf_threshold: float = _float("VISION_CONF_THRESHOLD", 0.40)
    imgsz: int = _int("VISION_IMGSZ", 640)
    max_photos: int = _int("VISION_MAX_PHOTOS", 3)
    max_file_mb: int = _int("VISION_MAX_FILE_MB", 10)
    max_video_mb: int = _int("VISION_MAX_VIDEO_MB", 60)
    # 多模态大模型识别（OpenAI 兼容接口，可选）
    vlm_enabled: bool = _bool("VLM_ENABLED", False)
    vlm_base_url: str = _str("VLM_BASE_URL", "")
    vlm_api_key: str = _str("VLM_API_KEY", "")
    vlm_model: str = _str("VLM_MODEL", "")
    vlm_timeout: int = _int("VLM_TIMEOUT", 30)
    vlm_max_targets: int = _int("VLM_MAX_TARGETS", 10)
    # YOLO 置信度低于该值时，hybrid 模式改由大模型复核
    vlm_trigger_confidence: float = _float("VLM_TRIGGER_CONFIDENCE", 0.5)
    # Q-1 扩展位：按类别覆盖阈值（本期仅全局项）
    confidence_by_category: Dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class RiskConfig:
    """风险分级阈值（FR-5.1、FR-5.2）。"""

    area_ratio_high: float = _float("RISK_AREA_RATIO_HIGH", 0.15)
    trash_count_mid: int = _int("RISK_TRASH_COUNT_MID", 5)
    area_ratio_mid: float = _float("RISK_AREA_RATIO_MID", 0.10)


@dataclass(frozen=True)
class KnowledgeConfig:
    """知识库配置（FR-4.1～FR-4.5、NFR-5.3）。"""

    mode: str = _str("KNOWLEDGE_MODE", "auto")
    persist_dir: str = _str("KNOWLEDGE_PERSIST_DIR", "storage/chroma")
    top_k: int = _int("KNOWLEDGE_TOP_K", 3)
    min_score: float = _float("KNOWLEDGE_MIN_SCORE", 0.35)
    collection: str = _str("KNOWLEDGE_COLLECTION", "ningxia_yellow_river_v1")
    embedding_dir: str = _str("KNOWLEDGE_EMBEDDING_DIR", "backend/models/all-MiniLM-L6-v2")
    # 首次加载 sentence-transformers 在 CPU 上约 30～40 秒，默认放宽到 60 秒
    embedding_timeout_s: int = _int("KNOWLEDGE_EMBEDDING_TIMEOUT_S", 60)


@dataclass(frozen=True)
class GraphConfig:
    """编排预算（FR-9.7、NFR-1.2）。"""

    total_timeout_s: int = _int("GRAPH_TOTAL_TIMEOUT_S", 60)
    recognize_timeout_s: int = _int("GRAPH_RECOGNIZE_TIMEOUT_S", 45)
    retrieve_timeout_s: int = _int("GRAPH_RETRIEVE_TIMEOUT_S", 5)
    compose_timeout_s: int = _int("GRAPH_COMPOSE_TIMEOUT_S", 8)


@dataclass(frozen=True)
class LLMConfig:
    """文案引擎配置（FR-6.6、FR-6.7、C-3）。"""

    enabled: bool = _bool("LLM_ENABLED", False)
    base_url: str = _str("LLM_BASE_URL", "")
    api_key: str = _str("LLM_API_KEY", "")
    model: str = _str("LLM_MODEL", "")
    timeout_s: int = _int("LLM_TIMEOUT_S", 8)


@dataclass(frozen=True)
class StorageConfig:
    """存储路径（C-1、FR-7.5）。"""

    root: Path = ROOT_DIR / "storage"
    uploads: Path = ROOT_DIR / "storage" / "uploads"
    annotated: Path = ROOT_DIR / "storage" / "annotated"
    exports: Path = ROOT_DIR / "storage" / "exports"
    logs: Path = ROOT_DIR / "storage" / "logs"
    db_path: Path = ROOT_DIR / "storage" / "patrol.db"
    ledger_path: str = _str("STORAGE_LEDGER_PATH", "storage/exports/巡检台账.xlsx")
    placeholder_image: Path = BACKEND_DIR / "assets" / "placeholder.jpg"

    def ensure_dirs(self) -> None:
        """启动时创建全部存储目录（NFR-6.3）。"""
        for path in (self.uploads, self.annotated, self.exports, self.logs):
            path.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Settings:
    """全局配置聚合对象。"""

    app_name: str = "黄河护哨·宁夏沿黄生态网格员巡护智能体"
    api_prefix: str = "/api/v1"
    demo_mode: bool = _bool("APP_DEMO_MODE", True)
    host: str = _str("APP_HOST", "127.0.0.1")
    port: int = _int("APP_PORT", 8000)
    vision: VisionConfig = field(default_factory=VisionConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    knowledge: KnowledgeConfig = field(default_factory=KnowledgeConfig)
    graph: GraphConfig = field(default_factory=GraphConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)

    def resolve_path(self, value: str | Path) -> Path:
        """把相对路径解析为工程根目录下的绝对路径。"""
        path = Path(value)
        return path if path.is_absolute() else ROOT_DIR / path


settings = Settings()