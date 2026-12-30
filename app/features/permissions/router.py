from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.auth import is_admin, require_admin, require_super_admin
from app.core.errors import handle_errors, raise_forbidden
from app.core.response import ok
from app.features.permissions import service
from app.features.permissions.schemas import (
    MenuAddRequest,
    MenuPermissionRequest,
    MenuUpdateRequest,
)

router = APIRouter(tags=["Permission"])


@router.get("/menus/all")
@handle_errors("查询菜单")
def menus_all(
    parent_id: Optional[int] = None,
    _: dict = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    return ok(service.list_menu_tree(db, parent_id), "查询菜单成功")


@router.post("/menus/add")
@handle_errors("新增菜单")
def menus_add(
    request: MenuAddRequest,
    current_user: dict = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    creator_id = current_user["user_id"]
    return ok({"id": service.create_menu(db, request, creator_id)}, "新增菜单成功")


@router.put("/menus/update/{id}")
@handle_errors("修改菜单")
def menus_update(
    id: int,
    request: MenuUpdateRequest,
    current_user: dict = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    updater_id = current_user["user_id"]
    service.update_menu(db, id, request, updater_id)
    return ok({"id": id}, "修改菜单成功")


@router.delete("/menus/delete/{id}")
@handle_errors("删除菜单")
def menus_delete(
    id: int, _: dict = Depends(require_super_admin), db: Session = Depends(get_db)
):
    service.delete_menu(db, id)
    return ok({"id": id}, "删除菜单成功")


@router.get("/menus/by-role/{role_id}")
@handle_errors("查询菜单")
def get_menus_by_role(
    role_id: int, _: dict = Depends(require_super_admin), db: Session = Depends(get_db)
):
    return ok(service.get_role_menu_tree(db, role_id), "查询菜单成功")


@router.post("/permissions/assign")
@handle_errors("分配菜单权限")
def assign_permissions(
    request: MenuPermissionRequest,
    current_user: dict = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    creator_id = current_user["user_id"]
    return ok(service.assign_permissions(db, request, creator_id), "分配菜单权限成功")


@router.get("/permissions/by-role/{role_id}")
@handle_errors("查询角色权限")
def get_permissions_by_role(
    role_id: int, _: dict = Depends(require_super_admin), db: Session = Depends(get_db)
):
    return ok(service.list_role_permissions(db, role_id), "查询角色权限成功")


@router.get("/menus/current")
@handle_errors("查询菜单")
def get_current_user_menus(
    request: Request,
    user_id: Optional[int] = Query(None, ge=1, description="兼容旧参数，当前登录用户 ID"),
    db: Session = Depends(get_db),
):
    """根据当前登录用户获取菜单；管理员可用 user_id 查询指定用户。"""
    current_user = request.state.user
    if user_id is not None and user_id != current_user["user_id"]:
        if not is_admin(current_user):
            raise_forbidden("只能查询本人的菜单")
    target_user_id = user_id or current_user["user_id"]
    if is_admin(current_user):
        tree, message = service.get_user_menu_tree(db, target_user_id)
    else:
        tree = service.get_role_menu_tree_for_role_code(db, current_user.get("role"))
        message = "查询菜单成功"
    return ok(tree, message)
