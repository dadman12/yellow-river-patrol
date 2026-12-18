"""法规语义检索与结果整形（FR-4.1～FR-4.4、DC-4）。

输入：隐患类别去重列表 + 巡护备注
输出：(ClauseHit 列表[≤3], 状态 hit/miss/degraded)

约定：
1. 查询 = 类别 + 备注（备注为空仅用类别）；
2. 先召回 top_k*2 再整形：同编号去重、空原文丢弃、按分数降序截断；
3. 最高分低于 min_score 视为"未匹配"（miss），不硬凑条数；
4. 检索异常上抛，由编排节点统一降级为 degraded。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

from app.core.config import settings
from app.core.constants import ClauseStatus
from app.models.entities import ClauseHit
from app.tools.knowledge.embedding import chroma_available, get_embedding_function, knowledge_mode
from app.tools.knowledge.verifier import verify_clause


def _keyword_index_path() -> Path:
    return settings.resolve_path(settings.knowledge.persist_dir) / "keyword_index.json"


def _load_keyword_index() -> List[Dict[str, Any]]:
    path = _keyword_index_path()
    if not path.exists():
        raise RuntimeError("知识库尚未构建，请先执行 scripts/init_kb.py")
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload.get("clauses", [])


def _match_note(categories: List[str], clause: Dict[str, Any]) -> str:
    """生成 ≤60 字的匹配度说明（不输出条款原文）。"""
    shared = [c for c in categories if c in (clause.get("categories") or [])]
    if shared:
        note = f"与{'、'.join(shared[:2])}隐患直接相关"
    elif categories:
        note = f"可作为{'、'.join(categories[:2])}隐患的处置参考"
    else:
        note = "通用巡护处置参考"
    return note[:60]


def _keyword_search(categories: List[str], remark: str) -> Tuple[List[ClauseHit], str]:
    """类别 + 关键词匹配（离线降级路径），打分规则透明可复现。"""
    clauses = _load_keyword_index()
    query_text = f"{' '.join(categories)} {remark}".lower()

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for clause in clauses:
        score = 0.0
        clause_categories = clause.get("categories") or []
        if any(category in clause_categories for category in categories):
            score += 0.55
        hit_keywords = 0
        for keyword in clause.get("keywords") or []:
            if keyword and keyword.lower() in query_text:
                hit_keywords += 1
        score += min(hit_keywords * 0.15, 0.30)
        if any(category and category in clause.get("text", "") for category in categories):
            score += 0.10
        score = round(min(score, 1.0), 3)
        if score > 0:
            scored.append((score, clause))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    if not scored:
        return [], ClauseStatus.MISS.value

    best = scored[0][0]
    if best < settings.knowledge.min_score:
        return [], ClauseStatus.MISS.value

    hits: List[ClauseHit] = []
    seen = set()
    for score, clause in scored[: settings.knowledge.top_k * 2]:
        clause_no = clause["clause_no"]
        if clause_no in seen or not str(clause.get("text", "")).strip():
            continue
        seen.add(clause_no)
        hits.append(
            ClauseHit(
                clause_no=clause_no,
                law_name=clause.get("law_name", "宁夏黄河保护条例（节选）"),
                text=clause["text"],
                match_note=_match_note(categories, clause),
                score=score,
                verified=verify_clause(clause_no, clause["text"]),
            )
        )
        if len(hits) >= settings.knowledge.top_k:
            break

    hits = [hit for hit in hits if hit.verified]  # 原文校验不通过一律剔除（SC-3）
    return hits, ClauseStatus.HIT.value if hits else ClauseStatus.MISS.value


def _vector_search(categories: List[str], remark: str) -> Tuple[List[ClauseHit], str]:
    """Chroma 语义检索路径。"""
    from chromadb import PersistentClient

    from app.tools.knowledge.build_index import current_collection

    client = PersistentClient(path=str(settings.resolve_path(settings.knowledge.persist_dir)))
    collection = client.get_collection(
        current_collection(), embedding_function=get_embedding_function()
    )
    query = " ".join(categories + ([remark] if remark else [])) or "黄河生态巡护"
    result = collection.query(query_texts=[query], n_results=settings.knowledge.top_k * 2)
    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]

    hits: List[ClauseHit] = []
    seen = set()
    for index, metadata in enumerate(metadatas):
        clause_no = str(metadata.get("clause_no", ""))
        text = str(metadata.get("text", "")).strip()
        if not clause_no or not text or clause_no in seen:
            continue
        seen.add(clause_no)
        # Chroma 距离越小越相似，转为 0～1 的相似度分数
        distance = float(distances[index]) if index < len(distances) else 1.0
        score = round(max(0.0, 1.0 - distance), 3)
        hits.append(
            ClauseHit(
                clause_no=clause_no,
                law_name=str(metadata.get("law_name", "宁夏黄河保护条例（节选）")),
                text=text,
                match_note=_match_note(categories, {"categories": str(metadata.get("categories", "")).split("、")}),
                score=score,
                verified=verify_clause(clause_no, text),
            )
        )

    if not hits:
        return _keyword_fallback(categories, remark)
    best = max(hit.score for hit in hits)
    if best < settings.knowledge.min_score:
        # 中文语义在英文嵌入模型下可能偏低：回退关键词匹配，避免"应命中却报未匹配"
        return _keyword_fallback(categories, remark)
    hits = [hit for hit in hits if hit.verified][: settings.knowledge.top_k]
    return hits, ClauseStatus.HIT.value if hits else ClauseStatus.MISS.value


def _keyword_fallback(categories: List[str], remark: str) -> Tuple[List[ClauseHit], str]:
    """向量召回不足时的关键词兜底（不改接口与返回结构）。"""
    from app.core.logging import log_event

    hits, status = _keyword_search(categories, remark)
    if status == ClauseStatus.HIT.value:
        log_event("retrieve_fallback", "向量命中分数不足，已回退关键词匹配", categories="、".join(categories))
    return hits, status


def search_clauses(categories: List[str], remark: str = "") -> Tuple[List[ClauseHit], str]:
    """知识库检索入口。

    输入：隐患类别列表（去重由调用方保证）、巡护备注
    输出：条款列表（≤3）与状态（hit/miss/degraded）
    """
    unique_categories = [c for c in dict.fromkeys(categories) if c]
    try:
        if knowledge_mode() == "vector":
            return _vector_search(unique_categories, remark)
        return _keyword_search(unique_categories, remark)
    except Exception as exc:
        # 检索不可用：返回降级状态，由编排层记录并继续
        from app.core.logging import log_event

        log_event("retrieve_degraded", f"法规检索异常：{exc}")
        return [], ClauseStatus.DEGRADED.value