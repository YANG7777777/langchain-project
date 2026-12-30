from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import PAGE_SIZE_MAX
from app.core.database import get_db
from app.core.auth import require_admin, require_super_admin
from app.core.errors import handle_errors
from app.core.response import ok
from app.features.roles import service
from app.features.roles.schemas import RoleAddRequest, RoleUpdateRequest

router = APIRouter(tags=["Roles"])


# 获取所有角色（数量有限，直接返回数组，不分页）
@router.get("/roles/all")
@handle_errors("查询角色列表")
def roles_all(
    id: Optional[int] = None,
    role_name: Optional[str] = None,
    limit: int = Query(PAGE_SIZE_MAX, ge=1, le=PAGE_SIZE_MAX),
    _: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    roles = service.list_roles(db, role_id=id, role_name=role_name, limit=limit)
    return ok(roles, "查询角色列表成功")


# 获取角色详情
@router.get("/roles/detail/{id}")
@handle_errors("查询角色详情")
def roles_detail(id: int, _: dict = Depends(require_admin), db: Session = Depends(get_db)):
    return ok(service.get_role(db, id), "查询角色详情成功")


# 新增角色
@router.post("/roles/add")
@handle_errors("新增角色")
def roles_add(
    request: RoleAddRequest,
    current_user: dict = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    creator_id = current_user["user_id"]
    return ok(service.create_role(db, request, creator_id), "新增角色成功")


# 修改角色
@router.put("/roles/update/{id}")
@handle_errors("修改角色")
def roles_update(
    id: int,
    request: RoleUpdateRequest,
    current_user: dict = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    updater_id = current_user["user_id"]
    return ok(service.update_role(db, id, request, updater_id), "修改角色成功")


# 删除角色
@router.delete("/roles/delete/{id}")
@handle_errors("删除角色")
def roles_delete(id: int, _: dict = Depends(require_super_admin), db: Session = Depends(get_db)):
    service.delete_role(db, id)
    return ok({"id": id}, "删除角色成功")
