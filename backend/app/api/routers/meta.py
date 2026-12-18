"""元信息与健康检查（NFR-4.4、NFR-6.3、NFR-5.1）。

/meta   ：演示模式声明、枚举、能力可用性（前端启动时读取）
/health ：依赖就绪情况（启动自检与现场排障）

注意：这两个接口必须"秒级返回"，不得触发嵌入模型或 YOLO 权重的重加载，
否则页面首次打开会被模型冷启动拖慢。这里只做轻量能力探测。
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from app.api.schemas.common import ok
from app.core.config import settings
from app.core.constants import ALL_CATEGORIES, RiskLevel
from app.tools.knowledge.build_index import load_source
from app.tools.knowledge.embedding import chroma_available
from app.tools.vision.factory import provider_info

router = APIRouter(tags=["meta"])


def _clause_total() -> int:
    """从源文本读取条款数量（不加载嵌入模型）。"""
    try:
        return len(load_source())
    except Exception:
        return 0


def _light_knowledge_mode() -> str:
    """轻量判断检索模式：只检查依赖与模型目录，不实际加载模型。"""
    if settings.knowledge.mode == "keyword":
        return "keyword"
    if not chroma_available():
        return "keyword"
    model_dir = settings.resolve_path(settings.knowledge.embedding_dir)
    if not Path(model_dir).exists():
        return "keyword"
    return "vector"


@router.get("/meta")
async def meta() -> dict:
    """返回演示模式与能力可用性。"""
    total = _clause_total()
    return ok(
        {
            "demo_mode": settings.demo_mode,
            "demo_notice": "演示模式：无账号鉴权，数据仅存于本机",
            "categories": ALL_CATEGORIES,
            "risk_levels": [level.value for level in RiskLevel],
            "capabilities": {
                "vision": provider_info(),
                "knowledge": {
                    "ready": total > 0,
                    "clauses": total,
                    "collection": settings.knowledge.collection,
                    "mode": _light_knowledge_mode(),
                },
                "composer": {
                    "mode": "llm+template" if settings.llm.enabled else "template",
                },
            },
        },
        "ok",
    )


@router.get("/health")
async def health() -> dict:
    """返回数据库、存储、权重与知识库就绪情况（不触发模型重加载）。"""
    checks = {}

    try:
        from app.core.db import get_conn

        get_conn().execute("SELECT 1").fetchone()
        checks["database"] = {"status": "ok", "path": str(settings.storage.db_path)}
    except Exception as exc:
        checks["database"] = {"status": "fail", "detail": str(exc)}

    try:
        settings.storage.ensure_dirs()
        checks["storage"] = {"status": "ok", "path": str(settings.storage.root)}
    except Exception as exc:
        checks["storage"] = {"status": "fail", "detail": str(exc)}

    weight = settings.resolve_path(settings.vision.model_path)
    vision = provider_info()
    checks["model"] = {
        "status": "ok" if Path(weight).exists() else "warn",
        "path": str(weight),
        "provider": vision.get("provider"),
        "weight_class_count": vision.get("weight_class_count"),
    }

    total = _clause_total()
    checks["knowledge"] = {
        "status": "ok" if total else "warn",
        "clauses": total,
        "mode": _light_knowledge_mode(),
    }

    overall = "ok" if all(item["status"] == "ok" for item in checks.values()) else "degraded"
    return ok({"status": overall, "checks": checks}, "ok")