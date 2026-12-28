from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.crypto import get_public_key_string
from app.core.database import get_db
from app.core.errors import handle_errors
from app.core.response import fail_internal, ok
from app.features.auth import service
from app.features.auth.schemas import UserLoginRequest, UserResponse

router = APIRouter(tags=["Login"])


# 获取RSA公钥
@router.get("/login/public-key", response_model=dict)
async def get_rsa_public_key():
    # 这个接口的返回体是 public_key 而不是 data，所以不走 handle_errors
    try:
        return {
            "status": "ok",
            "message": "获取公钥成功",
            "public_key": get_public_key_string(),
        }
    except Exception as e:
        result = fail_internal(e, "获取公钥")
        return {"status": "error", "message": result["message"], "public_key": None}


# 用户登录
@router.post("/login", response_model=UserResponse)
@handle_errors("登录")
async def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    return ok(service.login(db, request.username, request.password), "登录成功")


# 用户退出登录
@router.post("/logout")
async def logout(request: Request):
    # Token 是无状态 JWT，服务端没有可失效的会话，这里只是给前端一个清理本地
    # 存储的时机
    return ok(None, "退出登录成功")
