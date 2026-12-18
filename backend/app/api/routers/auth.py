"""演示登录接口（内存令牌，不接入生产鉴权）。

说明：
1. 仅用于演示登录流程与前端路由守卫，账号固定、令牌存于进程内存；
2. 服务重启后令牌自动失效，需重新登录；
3. 现有巡护接口仍按演示模式运行（X-Operator / 默认演示用户），
   本模块不改变既有业务链路的鉴权方式。
"""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Request

from app.api.schemas.auth import LoginRequest
from app.api.schemas.common import ok
from app.core.errors import BizError
from app.core.logging import log_event

router = APIRouter(prefix="/auth", tags=["auth"])

# 令牌有效期：8 小时（覆盖一整天的现场演示）
_TOKEN_TTL = timedelta(hours=8)

# 演示账号（固定，不存数据库）
_DEMO_USERS = {
    "admin": {"password": "DemoOnly-2026", "name": "演示管理员", "role": "网格管理员"},
    "grid": {"password": "DemoOnly-2026", "name": "生态网格员", "role": "一线巡护员"},
}

# token -> {username, name, role, expires_at}
_tokens: dict[str, dict] = {}
_token_lock = threading.Lock()


def _issue_token(username: str, user: dict) -> dict:
    """签发令牌并返回登录结果。"""
    token = f"tk_{uuid.uuid4().hex}"
    expires_at = datetime.now() + _TOKEN_TTL
    with _token_lock:
        _tokens[token] = {
            "username": username,
            "name": user["name"],
            "role": user["role"],
            "expires_at": expires_at,
        }
    return {
        "token": token,
        "user": {"username": username, "name": user["name"], "role": user["role"]},
        "expires_in": int(_TOKEN_TTL.total_seconds()),
    }


def _read_bearer(request: Request) -> str:
    """从 Authorization 头提取 Bearer 令牌。"""
    header = (request.headers.get("Authorization") or "").strip()
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return ""


def _require_session(request: Request) -> dict:
    """校验令牌，返回会话信息；无效或过期抛 AUTH_REQUIRED。"""
    token = _read_bearer(request)
    if not token:
        raise BizError("AUTH_REQUIRED")

    with _token_lock:
        session = _tokens.get(token)
        if session and datetime.now() > session["expires_at"]:
            _tokens.pop(token, None)
            session = None

    if not session:
        raise BizError("AUTH_REQUIRED")

    return {
        "token": token,
        "username": session["username"],
        "name": session["name"],
        "role": session["role"],
        "expires_at": session["expires_at"].strftime("%Y-%m-%d %H:%M:%S"),
    }


@router.post("/login", summary="登录（演示账号）")
def login(payload: LoginRequest) -> dict:
    """校验演示账号并签发令牌。"""
    username = payload.username.strip().lower()
    user = _DEMO_USERS.get(username)

    if not user or user["password"] != payload.password:
        raise BizError("AUTH_INVALID")

    data = _issue_token(username, user)
    log_event("auth_login", "演示账号登录", username=username, role=user["role"])
    return ok(data, "登录成功")


@router.get("/me", summary="获取当前登录用户")
def me(request: Request) -> dict:
    """返回当前会话用户信息。"""
    session = _require_session(request)
    return ok(
        {
            "user": {
                "username": session["username"],
                "name": session["name"],
                "role": session["role"],
            },
            "expires_at": session["expires_at"],
        }
    )


@router.post("/logout", summary="退出登录")
def logout(request: Request) -> dict:
    """注销当前令牌（令牌不存在时同样返回成功）。"""
    token = _read_bearer(request)
    if token:
        with _token_lock:
            _tokens.pop(token, None)
    return ok(None, "已退出登录")