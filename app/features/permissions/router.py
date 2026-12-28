from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import handle_errors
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
async def menus_all(parent_id: Optional[int] = None, db: Session = Depends(get_db)):
    return ok(service.list_menu_tree(db, parent_id), "查询菜单成功")


@router.post("/menus/add")
@handle_errors("新增菜单")
async def menus_add(
    request: MenuAddRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    return ok({"id": service.create_menu(db, request, creator_id)}, "新增菜单成功")


@router.put("/menus/update/{id}")
@handle_errors("修改菜单")
async def menus_update(
    id: int,
    request: MenuUpdateRequest,
    updater_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    service.update_menu(db, id, request, updater_id)
    return ok({"id": id}, "修改菜单成功")


@router.delete("/menus/delete/{id}")
@handle_errors("删除菜单")
async def menus_delete(id: int, db: Session = Depends(get_db)):
    service.delete_menu(db, id)
    return ok({"id": id}, "删除菜单成功")


@router.get("/menus/by-role/{role_id}")
@handle_errors("查询菜单")
async def get_menus_by_role(role_id: int, db: Session = Depends(get_db)):
    return ok(service.get_role_menu_tree(db, role_id), "查询菜单成功")


@router.post("/permissions/assign")
@handle_errors("分配菜单权限")
async def assign_permissions(
    request: MenuPermissionRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    return ok(service.assign_permissions(db, request, creator_id), "分配菜单权限成功")


@router.get("/permissions/by-role/{role_id}")
@handle_errors("查询角色权限")
async def get_permissions_by_role(role_id: int, db: Session = Depends(get_db)):
    return ok(service.list_role_permissions(db, role_id), "查询角色权限成功")


@router.get("/menus/current")
@handle_errors("查询菜单")
async def get_current_user_menus(
    user_id: int = Query(..., ge=1, description="当前登录用户 ID"),
    db: Session = Depends(get_db),
):
    """根据用户 ID 获取其角色对应的菜单。必须传 user_id，避免无参泄露全部菜单。"""
    tree, message = service.get_user_menu_tree(db, user_id)
    return ok(tree, message)
