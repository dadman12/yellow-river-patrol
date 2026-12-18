"""FastAPI 应用装配（NFR-6.3、NFR-4.4）。

职责：路由注册、静态目录挂载、全局异常处理、启动生命周期钩子。
启动时自动建表与建目录，并在知识库为空时自动构建关键词索引，
保证"零额外操作即可跑通首次提交"。
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.middlewares.error_handler import register_exception_handlers
from app.api.middlewares.request_log import request_log_middleware
from app.api.routers import auth, chat, events, files, live, meta, patrols, vision
from app.core.config import settings
from app.core.db import init_schema
from app.core.logging import log_event


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动自检：建表、建目录、后台预热知识库与嵌入模型。"""
    settings.storage.ensure_dirs()
    try:
        init_schema()
        log_event("startup", "数据库初始化完成", db=str(settings.storage.db_path))
    except Exception as exc:
        log_event("startup_failed", f"数据库初始化失败：{exc}")
        raise

    # 后台预热：避免首个提交承担 25～40 秒的嵌入模型冷启动
    import threading

    def _warmup() -> None:
        try:
            from app.tools.knowledge.build_index import build, clause_count
            from app.tools.knowledge.embedding import get_embedding_function

            if clause_count() == 0:
                build()
                log_event("startup", "知识库为空，已在后台构建")
            else:
                get_embedding_function()
                log_event("startup", "嵌入模型预热完成")
        except Exception as exc:
            log_event("startup_warn", f"知识库/嵌入模型预热失败（可手动执行 init_kb.py）：{exc}")

    threading.Thread(target=_warmup, name="kb-warmup", daemon=True).start()

    yield


app = FastAPI(
    title="黄河护哨·宁夏沿黄生态网格员巡护智能体",
    version="1.0.0",
    description="带工具调用能力的生态巡护智能体：识别 → 检索 → 分级 → 工单 → 导出",
    lifespan=lifespan,
)

# 演示模式允许局域网手机直连；生产环境收敛为具体来源
_cors_origins = ["*"] if settings.demo_mode else ["http://localhost:5173", "http://127.0.0.1:5173"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=not settings.demo_mode,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Trace-Id", "X-Photo-Missing"],
)

app.middleware("http")(request_log_middleware)
register_exception_handlers(app)

API_PREFIX = "/api/v1"
app.include_router(meta.router, prefix=API_PREFIX)
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(events.router, prefix=API_PREFIX)
app.include_router(patrols.router, prefix=API_PREFIX)
app.include_router(live.router, prefix=API_PREFIX)
app.include_router(vision.router, prefix=API_PREFIX)
app.include_router(chat.router, prefix=API_PREFIX)
app.include_router(files.router, prefix=API_PREFIX)

@app.get("/demo", include_in_schema=False)
async def demo_page():
    """零依赖演示页：无需 npm 构建，直接用浏览器打开即可跑通闭环。"""
    from fastapi.responses import FileResponse

    path = settings.storage.root.parent / "frontend" / "demo.html"
    if not path.exists():
        return {"code": "INTERNAL_ERROR", "message": "演示页文件不存在"}
    return FileResponse(str(path), media_type="text/html")


class SPAStaticFiles(StaticFiles):
    """静态托管 + Vue history 路由回退。

    StaticFiles 只识别真实文件；直接访问 /m/capture、/dashboard 等前端路由时，
    服务器找不到文件会返回 404。这里对非 API 的无扩展名路径回退到
    index.html，交给 Vue Router 处理。
    """

    async def get_response(self, path, scope):
        from starlette.exceptions import HTTPException as StarletteHTTPException

        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            response = None

        if response is not None and response.status_code != 404:
            self._apply_cache_header(path, response)
            return response

        # API、演示页、静态资源与带扩展名的文件不做回退（path 可能带前导斜杠）
        relative = path.lstrip("/")
        if relative.startswith(("api/", "demo", "static/")) or "." in Path(relative).name:
            if response is not None:
                return response
            raise StarletteHTTPException(status_code=404)

        fallback = await super().get_response("index.html", scope)
        # index.html 引用带哈希的构建产物，不能强缓存；否则发版后旧页面会请求已删除的 chunk
        fallback.headers["Cache-Control"] = "no-cache, must-revalidate"
        return fallback

    @staticmethod
    def _apply_cache_header(path: str, response) -> None:
        name = Path(path).name
        if name in {"", "index.html"}:
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        elif path.startswith("assets/"):
            # 演示期前端可能未重新构建、直接热修补丁，关闭长缓存以便普通刷新即可生效
            response.headers.setdefault("Cache-Control", "no-cache, must-revalidate")


@app.get("/api/v1/ping")
async def ping() -> dict:
    """轻量连通性探测。"""
    return {"code": "OK", "message": "pong"}


# 前端构建产物存在时可直接由后端托管（单端口演示）
# 注意：mount("/") 会吞掉之后注册的普通路由，因此必须放在所有 API 路由之后
_DIST = settings.storage.root.parent / "frontend" / "dist"
if _DIST.exists():
    app.mount("/", SPAStaticFiles(directory=str(_DIST), html=True), name="frontend")