from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.constants import ROLE_CODE_MAX, ROLE_CODE_MIN, ROLE_EMPLOYEE
from app.utils.validators import validate_email


class BlogsResponse(BaseModel):
    status: str = Field("ok", description="状态")
    message: str = Field(..., description="状态描述")
    data: Optional[dict] = Field(None, description="额外数据")

class BlogsListResponse(BaseModel):
    status: str = Field("ok", description="状态")
    message: str = Field(..., description="状态描述")
    data: Optional[list] = Field(None, description="博客列表")

class BlogsAddRequest(BaseModel):
    title: str = Field(..., min_length=1, description="博客标题")
    content: str = Field(..., min_length=1, description="博客内容")

class BlogsUpdateRequest(BaseModel):
    title: str = Field(..., min_length=1, description="博客标题")
    content: str = Field(..., min_length=1, description="博客内容")

class UserResponse(BaseModel):
    status: str = Field("ok", description="状态")
    message: str = Field(..., description="状态描述")
    data: Optional[dict] = Field(None, description="用户数据")

class UserAddRequest(BaseModel):
    # username / password / email 在库里都是 NOT NULL，原先声明成 Optional，
    # 不传就会以 IntegrityError 的形式炸在插入语句上
    username: str = Field(..., min_length=1, max_length=50, description="用户名")
    password: str = Field(..., min_length=6, max_length=255, description="密码")
    # 用自带的正则校验而不是 pydantic 的 EmailStr，后者需要额外装 email-validator
    email: str = Field(..., max_length=100, description="邮箱")
    role: int = Field(ROLE_EMPLOYEE, ge=ROLE_CODE_MIN, le=ROLE_CODE_MAX, description="角色: 0-超管, 1-管理员, 2-员工")

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: str) -> str:
        parsed = validate_email(v)
        if not parsed:
            raise ValueError("邮箱不能为空")
        return parsed

class UserUpdateRequest(BaseModel):
    username: Optional[str] = Field(None, min_length=1, max_length=50, description="用户名")
    password: Optional[str] = Field(None, min_length=6, max_length=255, description="密码")
    email: Optional[str] = Field(None, max_length=100, description="邮箱")
    role: Optional[int] = Field(None, ge=ROLE_CODE_MIN, le=ROLE_CODE_MAX, description="角色: 0-超管, 1-管理员, 2-员工")

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: Optional[str]) -> Optional[str]:
        return validate_email(v)

class UserLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50, description="用户名")
    password: str = Field(..., min_length=6, max_length=512, description="密码")

class DeepSeekResponse(BaseModel):
    answer: str = Field(..., description="回答内容")


class DeepSeekRequest(BaseModel):
    question: str = Field(..., min_length=1, description="用户问题")
    stream: bool = Field(False, description="是否流式返回")
