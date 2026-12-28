from typing import Optional

from pydantic import BaseModel, Field


class RoleAddRequest(BaseModel):
    role_name: str = Field(..., min_length=1, max_length=50, description="角色名称")
    # role_code 是 users.role 的关联键，必须唯一
    role_code: int = Field(..., ge=0, description="角色代码，users.role 关联该字段")
    role_id: Optional[int] = Field(None, ge=1, description="父角色ID，关联角色表")


class RoleUpdateRequest(BaseModel):
    role_name: Optional[str] = Field(None, min_length=1, max_length=50, description="角色名称")
    role_id: Optional[int] = Field(None, ge=1, description="父角色ID，关联角色表")
