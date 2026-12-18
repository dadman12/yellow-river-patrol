"""元信息与健康检查模型（NFR-4.4、NFR-6.3）。"""

from __future__ import annotations

from typing import Any, Dict, List

from app.api.schemas.common import FlexibleModel


class MetaInfo(FlexibleModel):
    demo_mode: bool
    demo_notice: str
    categories: List[str]
    risk_levels: List[str]
    capabilities: Dict[str, Any]


class HealthInfo(FlexibleModel):
    status: str
    checks: Dict[str, Any]