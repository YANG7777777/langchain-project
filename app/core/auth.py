"""JWT 鉴权。

- ``get_current_user``：FastAPI Depends，供路由按需注入
- ``AuthMiddleware``：全局拦截（白名单放行登录/文档）
"""

from __future__ import annotations

from typing import Optional

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.constants import ADMIN_ROLES, ROLE_SUPER_ADMIN
from app.core.errors import ForbiddenError, raise_forbidden
from app.core.security import decode_access_token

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


def parse_token_user(token: Optional[str]) -> Optional[dict]:
    """从 JWT 中解析当前用户；无效或过期返回 None。"""
    if not token:
        return None

    payload = decode_access_token(token)
    if not payload or "user_id" not in payload:
        return None

    try:
        employee_id = payload.get("employee_id")
        parsed_employee_id = int(employee_id) if employee_id else None
        return {
            "user_id": int(payload["user_id"]),
            "username": payload.get("sub", ""),
            "role": int(payload["role"]) if payload.get("role") is not None else None,
            "employee_id": parsed_employee_id,
        }
    except (TypeError, ValueError):
        return None


def parse_bearer_user(authorization: Optional[str]) -> Optional[dict]:
    """从 Authorization 头解析用户；无效返回 None。"""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization[7:].strip()
    return parse_token_user(token)


def _user_from_request(request: Request) -> dict:
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return user


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
) -> dict:
    """路由级依赖：要求有效 JWT。"""
    token = credentials.credentials if credentials else None
    user = parse_token_user(token)
    if user is None:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return user


def require_role(*roles: int):
    """限制接口只允许指定角色访问；全局鉴权中间件已校验 token。"""

    def dependency(request: Request) -> dict:
        user = _user_from_request(request)
        if user.get("role") not in roles:
            raise_forbidden()
        return user

    return dependency


def require_admin(request: Request) -> dict:
    user = _user_from_request(request)
    if user.get("role") not in ADMIN_ROLES:
        raise_forbidden()
    return user


def require_super_admin(request: Request) -> dict:
    user = _user_from_request(request)
    if user.get("role") != ROLE_SUPER_ADMIN:
        raise_forbidden("只有超级管理员可以执行该操作")
    return user


def is_admin(user: Optional[dict]) -> bool:
    return bool(user and user.get("role") in ADMIN_ROLES)


def require_employee_access(current_user: dict, employee_id: int) -> None:
    """普通员工只能访问自己的员工档案；管理员不受限制。"""
    if is_admin(current_user):
        return
    if current_user.get("employee_id") != employee_id:
        raise_forbidden("只能查看或操作本人的数据")


def scoped_employee_id(current_user: dict, requested_employee_id: Optional[int]) -> Optional[int]:
    """管理员按传入条件筛选；普通员工强制收敛到自己的员工 id。"""
    if is_admin(current_user):
        return requested_employee_id
    own_id = current_user.get("employee_id")
    if not isinstance(own_id, int):
        raise_forbidden("当前账号未关联员工档案")
    if requested_employee_id is not None and requested_employee_id != own_id:
        raise_forbidden("只能查看或操作本人的数据")
    return own_id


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
