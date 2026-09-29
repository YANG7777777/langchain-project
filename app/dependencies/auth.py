"""JWT 鉴权依赖。

登录签发的 token 此前未被任何路由校验。这里提供：
- ``get_current_user``：FastAPI Depends，供路由按需注入
- ``AuthMiddleware``：全局拦截（白名单放行登录/文档）
"""

from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.utils.jwt_utils import decode_access_token

_bearer = HTTPBearer(auto_error=False)

# 无需登录即可访问的路径（精确匹配）
PUBLIC_PATHS = {
    "/login",
    "/login/public-key",
    "/docs",
    "/redoc",
    "/openapi.json",
}

# 前缀白名单（Swagger 静态资源等）
PUBLIC_PREFIXES = ("/docs", "/redoc")


def _unauthorized(message: str = "未登录或登录已过期") -> JSONResponse:
    return JSONResponse(
        status_code=401,
        content={"status": "error", "message": message, "data": None},
    )


def parse_bearer_user(authorization: Optional[str]) -> Optional[dict]:
    """从 Authorization 头解析用户；无效返回 None。"""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:].strip()
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or "user_id" not in payload:
        return None
    return {
        "user_id": int(payload["user_id"]),
        "username": payload.get("sub", ""),
        "role": int(payload["role"]) if payload.get("role") is not None else None,
    }


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> dict:
    """路由级依赖：要求有效 JWT。"""
    token = credentials.credentials if credentials else None
    if not token:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    payload = decode_access_token(token)
    if not payload or "user_id" not in payload:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return {
        "user_id": int(payload["user_id"]),
        "username": payload.get("sub", ""),
        "role": int(payload["role"]) if payload.get("role") is not None else None,
    }


class AuthMiddleware(BaseHTTPMiddleware):
    """全局 JWT 校验；白名单路径与 CORS 预检直接放行。"""

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            return await call_next(request)

        path = request.url.path.rstrip("/") or "/"
        # /login 与 /login/public-key
        if path in PUBLIC_PATHS or any(path.startswith(p) for p in PUBLIC_PREFIXES):
            return await call_next(request)

        user = parse_bearer_user(request.headers.get("Authorization"))
        if user is None:
            return _unauthorized()

        request.state.user = user
        return await call_next(request)
