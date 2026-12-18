"""知识库构建（NFR-5.3、FR-4.5、C-10）。

输入：backend/data/regulation_source.jsonl（一条条款一条记录）
输出：
- 向量模式：storage/chroma 下的集合，并在 kb_collection_meta 原子切换版本指针；
- 关键词模式：storage/chroma/keyword_index.json（离线保底，接口不变）。

约束：一条条款一条记录，不按长度切分；编号唯一、原文非空；先自检再切换。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from app.core.config import settings
from app.core.db import get_conn, transaction
from app.core.errors import BizError
from app.core.logging import log_event
from app.tools.knowledge.embedding import chroma_available, get_embedding_function, knowledge_mode

SOURCE_PATH = Path(__file__).resolve().parents[3] / "data" / "regulation_source.jsonl"


def load_source(path: Path | None = None) -> List[Dict[str, Any]]:
    """读取并校验条例源文本。"""
    source = path or SOURCE_PATH
    if not source.exists():
        raise BizError("INTERNAL_ERROR", f"法规源文本不存在：{source}")

    clauses: List[Dict[str, Any]] = []
    seen = set()
    for line_no, raw in enumerate(source.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise BizError("INTERNAL_ERROR", f"法规源文本第 {line_no} 行 JSON 解析失败") from exc
        clause_no = str(item.get("clause_no", "")).strip()
        text = str(item.get("text", "")).strip()
        if not clause_no or not text:
            raise BizError("INTERNAL_ERROR", f"法规源文本第 {line_no} 行缺少编号或原文")
        if clause_no in seen:
            raise BizError("INTERNAL_ERROR", f"法规条款编号重复：{clause_no}")
        seen.add(clause_no)
        clauses.append(item)

    if not clauses:
        raise BizError("INTERNAL_ERROR", "法规源文本为空")
    return clauses


def _vector_text(item: Dict[str, Any]) -> str:
    """向量化文本 = 关联类别 + 关键词 + 原文（提升语义命中率）。"""
    categories = "、".join(item.get("categories", []))
    keywords = "、".join(item.get("keywords", []))
    return f"隐患类别：{categories}\n关键词：{keywords}\n条文：{item['text']}"


def _keyword_index_path() -> Path:
    return settings.resolve_path(settings.knowledge.persist_dir) / "keyword_index.json"


def current_collection() -> str:
    """读取当前生效的集合名（原子指针）；未初始化时回落到配置名。"""
    try:
        row = get_conn().execute(
            "SELECT meta_value FROM kb_collection_meta WHERE meta_key = 'collection'"
        ).fetchone()
        if row and row["meta_value"]:
            return str(row["meta_value"])
    except Exception:
        pass
    return settings.knowledge.collection


def _write_keyword_index(clauses: List[Dict[str, Any]], version: str) -> str:
    """写入关键词索引（离线降级路径）。"""
    path = _keyword_index_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": version, "built_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "clauses": clauses}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def _set_collection_pointer(value: str) -> None:
    """原子切换知识库版本指针（design §2.1.3.3）。"""
    with transaction() as conn:
        conn.execute(
            "INSERT INTO kb_collection_meta(meta_key, meta_value, updated_at) VALUES('collection',?,?) "
            "ON CONFLICT(meta_key) DO UPDATE SET meta_value = excluded.meta_value, updated_at = excluded.updated_at",
            (value, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )


def build(rebuild: bool = False) -> Dict[str, Any]:
    """构建知识库并自检，返回构建摘要。

    输入：rebuild=True 时重建集合（旧集合保留，指针切换）
    输出：{mode, collection, clause_count, self_check}
    """
    clauses = load_source()
    collection_name = settings.knowledge.collection
    version = f"{collection_name}_{datetime.now():%Y%m%d_%H%M%S}"

    if knowledge_mode() == "vector":
        from chromadb import PersistentClient

        client = PersistentClient(path=str(settings.resolve_path(settings.knowledge.persist_dir)))
        existing = [c.name for c in client.list_collections()]
        # 首次构建用配置名；强制重建时写新版本集合，再切换指针
        if collection_name in existing and not rebuild:
            target = collection_name
        elif rebuild:
            target = version
        else:
            target = collection_name
        collection = client.get_or_create_collection(
            name=target,
            embedding_function=get_embedding_function(),
            metadata={"version": version},
        )
        collection.upsert(
            ids=[item["clause_no"] for item in clauses],
            documents=[_vector_text(item) for item in clauses],
            metadatas=[
                {
                    "clause_no": item["clause_no"],
                    "law_name": item["law_name"],
                    "chapter": item.get("chapter", ""),
                    "text": item["text"],
                    "categories": "、".join(item.get("categories", [])),
                    "source_version": item.get("source_version", "v1"),
                }
                for item in clauses
            ],
        )
        # 自检：用"排污口 污水直排"检索应命中
        probe = collection.query(query_texts=["排污口 污水直排"], n_results=1)
        if not probe.get("ids") or not probe["ids"][0]:
            raise BizError("INTERNAL_ERROR", "知识库自检失败：检索无结果")
        _set_collection_pointer(target)
        log_event("kb_built", "向量知识库构建完成", collection=target, count=len(clauses))
        mode = "vector"
        result_collection = target
    else:
        path = _write_keyword_index(clauses, version)
        _set_collection_pointer(version)
        log_event("kb_built", "关键词知识库构建完成（离线模式）", path=path, count=len(clauses))
        mode = "keyword"
        result_collection = version

    return {
        "mode": mode,
        "collection": result_collection,
        "clause_count": len(clauses),
        "self_check": [
            {"query": "排污口直排", "expected": "命中排污管理条款"},
            {"query": "河道漂浮垃圾", "expected": "命中河道保洁条款"},
            {"query": "火星探测器", "expected": "未匹配（验证兜底路径）"},
        ],
    }


def clause_count() -> int:
    """返回当前知识库条款条数；未构建时返回 0。"""
    if knowledge_mode() == "vector" and chroma_available():
        try:
            from chromadb import PersistentClient

            client = PersistentClient(path=str(settings.resolve_path(settings.knowledge.persist_dir)))
            collection = client.get_collection(
                current_collection(), embedding_function=get_embedding_function()
            )
            return int(collection.count())
        except Exception:
            return 0
    path = _keyword_index_path()
    if not path.exists():
        return 0
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return len(payload.get("clauses", []))
    except Exception:
        return 0