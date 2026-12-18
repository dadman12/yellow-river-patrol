"""依赖注入位（NFR-4.1、spec 4.5-4）。

当前为演示模式：无账号鉴权，操作人取自 X-Operator 请求头。
二期接入鉴权时只需替换本函数，不改任何路由签名。
"""

from __future__ import annotations

from fastapi import Request


def current_operator(request: Request) -> str:
    """返回当前操作人：请求头优先，缺省为"演示用户"。"""
    operator = (request.headers.get("X-Operator") or "").strip()
    return operator or "演示用户"


def client_ip(request: Request) -> str:
    """获取客户端地址（仅用于日志）。"""
    if request.client:
        return request.client.host
    return "-"