from typing import Optional

import bcrypt
from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.constants import EMPLOYEE_RESIGNED, get_role_name
from app.dependencies.database import get_db
from app.schemas.models import UserLoginRequest, UserResponse
from app.utils.crypto import get_public_key_string, rsa_decrypt
from app.utils.jwt_utils import create_access_token
from app.utils.response import fail_internal

router = APIRouter(tags=["Login"])


# 获取RSA公钥
@router.get("/login/public-key", response_model=dict)
async def get_rsa_public_key():
    try:
        return {
            "status": "ok",
            "message": "获取公钥成功",
            "public_key": get_public_key_string(),
        }
    except Exception as e:
        result = fail_internal(e, "获取公钥")
        return {"status": "error", "message": result["message"], "public_key": None}


def _verify_password(raw_password: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash:
        return False
    try:
        # bcrypt 上限是 72 字节而不是 72 字符
        return bcrypt.checkpw(raw_password.encode("utf-8")[:72], stored_hash.encode("utf-8"))
    except ValueError:
        # 库里存的不是合法的 bcrypt 哈希（例如历史遗留的明文密码）
        return False


# 用户登录
@router.post("/login", response_model=UserResponse)
async def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    try:
        record = db.execute(
            text(
                "SELECT id, username, password, email, role FROM users "
                "WHERE username = :username LIMIT 1"
            ),
            {"username": request.username},
        ).fetchone()

        try:
            password = rsa_decrypt(request.password)
        except Exception:
            # 前端未加密时按明文处理（兼容旧调用方）
            password = request.password

        # 用户不存在和密码错误返回同一句文案，避免被用来枚举用户名
        if record is None or not _verify_password(password, record.password):
            return UserResponse(status="error", message="用户名或密码错误", data=None)

        # 关联员工已离职则禁止登录（users 暂无 is_active 列，用员工状态兜底）
        employee = db.execute(
            text(
                "SELECT id, name, status FROM employees WHERE user_id = :user_id LIMIT 1"
            ),
            {"user_id": record.id},
        ).fetchone()
        if employee is not None and employee.status == EMPLOYEE_RESIGNED:
            return UserResponse(
                status="error",
                message="账号已停用（员工已离职），如需恢复请联系管理员",
                data=None,
            )

        access_token = create_access_token(
            data={"sub": record.username, "user_id": str(record.id), "role": str(record.role)}
        )

        # employee_id 给前端区分「账号 id」与「员工档案 id」，避免请假审批等场景混用
        return UserResponse(
            status="ok",
            message="登录成功",
            data={
                "userInfo": {
                    "id": record.id,
                    "username": record.username,
                    "email": record.email,
                    "role": record.role,
                    "role_name": get_role_name(record.role),
                    "employee_id": employee.id if employee is not None else None,
                    "employee_name": employee.name if employee is not None else None,
                },
                "token": access_token,
            },
        )

    except SQLAlchemyError as e:
        result = fail_internal(e, "登录")
        return UserResponse(status="error", message=result["message"], data=None)
    except Exception as e:
        result = fail_internal(e, "登录")
        return UserResponse(status="error", message=result["message"], data=None)


# 用户退出登录
@router.post("/logout")
async def logout(request: Request):
    # Token 是无状态 JWT，服务端没有可失效的会话，这里只是给前端一个清理本地
    # 存储的时机
    return {"status": "ok", "message": "退出登录成功", "data": None}
