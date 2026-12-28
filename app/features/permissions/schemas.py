from typing import List, Optional

from pydantic import BaseModel, Field


class MenuAddRequest(BaseModel):
    menu_name: str = Field(..., min_length=1, max_length=100, description="菜单名称")
    menu_code: Optional[str] = Field(None, max_length=100, description="菜单代码")
    parent_id: Optional[int] = Field(None, ge=0, description="父菜单ID")
    menu_path: Optional[str] = Field(None, max_length=255, description="菜单路径")
    menu_icon: Optional[str] = Field(None, max_length=100, description="菜单图标")
    sort_order: Optional[int] = Field(0, description="排序")


class MenuUpdateRequest(BaseModel):
    menu_name: Optional[str] = Field(None, min_length=1, max_length=100, description="菜单名称")
    menu_code: Optional[str] = Field(None, max_length=100, description="菜单代码")
    parent_id: Optional[int] = Field(None, ge=0, description="父菜单ID")
    menu_path: Optional[str] = Field(None, max_length=255, description="菜单路径")
    menu_icon: Optional[str] = Field(None, max_length=100, description="菜单图标")
    sort_order: Optional[int] = Field(None, description="排序")


class MenuPermissionRequest(BaseModel):
    role_id: int = Field(..., ge=1, description="角色ID")
    menu_ids: List[int] = Field(..., description="菜单ID列表")
