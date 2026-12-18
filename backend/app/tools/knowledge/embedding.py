"""向量嵌入实现选择与降级（C-3、D-6、NFR-5.1）。

策略：
1. 优先使用本地化嵌入模型（backend/models/all-MiniLM-L6-v2，
   sentence-transformers 格式，随工程交付，无需联网下载）；
2. 强制离线：关闭 HuggingFace 联网与遥测，缓存目录指向工程 storage 内，
   避免受系统用户目录权限影响；
3. 模型目录缺失 / 依赖缺失 / 加载超时 / chromadb 不可用 → 返回 None，
   检索侧自动降级为"类别 + 关键词"匹配，接口签名不变。
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Any, Optional

from app.core.config import settings
from app.core.logging import log_event

_embedding: Optional[Any] = None
_attempted = False
_lock = threading.Lock()


def _prepare_offline_env() -> None:
    """把 HuggingFace 缓存与离线开关指向工程内可写目录（必须先于模型加载）。"""
    cache_dir = settings.storage.root / "hf_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("HF_HOME", str(cache_dir))
    os.environ.setdefault("TRANSFORMERS_CACHE", str(cache_dir))
    os.environ.setdefault("SENTENCE_TRANSFORMERS_HOME", str(cache_dir))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


def get_embedding_function() -> Optional[Any]:
    """返回嵌入函数；不可用返回 None（调用方据此降级）。"""
    global _embedding, _attempted
    if _attempted:
        return _embedding

    with _lock:
        if _attempted:
            return _embedding
        _attempted = True
        _prepare_offline_env()

        model_dir = settings.resolve_path(settings.knowledge.embedding_dir)
        if not Path(model_dir).exists():
            log_event(
                "embedding_missing",
                "本地嵌入模型目录缺失，知识库降级为关键词检索",
                path=str(model_dir),
            )
            return None

        started = time.time()
        try:
            from chromadb.utils import embedding_functions

            # 显式指定本地目录 + CPU，禁止任何联网下载行为
            _embedding = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name=str(model_dir),
                device="cpu",
            )
            elapsed = time.time() - started
            if elapsed > settings.knowledge.embedding_timeout_s:
                log_event("embedding_timeout", "嵌入模型加载超时，降级为关键词检索", elapsed_s=round(elapsed, 1))
                _embedding = None
            else:
                log_event(
                    "embedding_loaded",
                    "本地嵌入模型加载完成",
                    model=str(model_dir),
                    elapsed_s=round(elapsed, 1),
                )
        except Exception as exc:
            log_event("embedding_failed", f"嵌入模型加载失败：{exc}")
            _embedding = None
        return _embedding


def chroma_available() -> bool:
    """chromadb 是否可用。"""
    try:
        import chromadb  # noqa: F401

        return True
    except Exception:
        return False


def knowledge_mode() -> str:
    """返回当前实际检索模式：vector / keyword（供 /meta 展示）。"""
    if settings.knowledge.mode == "keyword":
        return "keyword"
    if not chroma_available():
        return "keyword"
    if get_embedding_function() is None:
        return "keyword"
    return "vector"


def reset_embedding_cache() -> None:
    """重置单例（切换模型或测试时使用）。"""
    global _embedding, _attempted
    with _lock:
        _embedding = None
        _attempted = False