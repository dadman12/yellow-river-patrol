"""条款原文一致性校验（FR-4.5、FR-10.5、SC-3）。

原则：以源文件原文为唯一基准，做"编号 + 原文"双向完全比对；
比对仅去除首尾空白，不修改任何标点，防止模型改写法规。
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Dict, Iterable, List

from app.core.logging import log_event
from app.tools.knowledge.build_index import SOURCE_PATH


@lru_cache(maxsize=1)
def _source_map() -> Dict[str, str]:
    """加载源文本索引：条款编号 -> 原文。"""
    mapping: Dict[str, str] = {}
    if not SOURCE_PATH.exists():
        return mapping
    for raw in SOURCE_PATH.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        clause_no = str(item.get("clause_no", "")).strip()
        if clause_no:
            mapping[clause_no] = str(item.get("text", "")).strip()
    return mapping


def verify_clause(clause_no: str, text: str) -> bool:
    """校验单条条款：编号存在且原文完全一致。

    输入：条款编号、待校验原文
    输出：True/False
    业务含义：任何改写、拼接、截断都会被拒绝引用，从源头杜绝"编造条款"。
    """
    expected = _source_map().get(str(clause_no).strip())
    if expected is None:
        log_event("clause_verify_failed", "条款编号不在源文本中", clause_no=clause_no)
        return False
    if expected != str(text).strip():
        log_event(
            "clause_verify_failed",
            "条款原文与源文本不一致，已拒绝引用",
            clause_no=clause_no,
            expected_len=len(expected),
            actual_len=len(str(text).strip()),
        )
        return False
    return True


def verified_clauses(clauses: Iterable[dict]) -> List[dict]:
    """批量过滤：仅保留校验通过的条款。"""
    return [
        clause
        for clause in clauses
        if verify_clause(str(clause.get("clause_no", "")), str(clause.get("text", "")))
    ]


def reload_source() -> None:
    """清空缓存（修改源文本后调用）。"""
    _source_map.cache_clear()