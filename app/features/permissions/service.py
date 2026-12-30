"""菜单与角色授权业务逻辑。"""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.errors import BusinessError
from app.features.permissions import repository as repo
from app.features.permissions.schemas import (
    MenuAddRequest,
    MenuPermissionRequest,
    MenuUpdateRequest,
)
from app.features.roles import repository as role_repo
from app.features.users import repository as user_repo


def _load_menu_dict(db: Session) -> dict:
    return {
        record.id: {
            "id": record.id,
            "menu_name": record.menu_name,
            "menu_code": record.menu_code,
            "parent_id": record.parent_id,
            "menu_path": record.menu_path,
            "menu_icon": record.menu_icon,
            "sort_order": record.sort_order,
            "creator_id": record.creator_id,
            "updater_id": record.updater_id,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
            "children": [],
        }
        for record in repo.list_menus(db)
    }


def _build_tree(menu_dict: dict, visible_ids: Optional[set] = None) -> list:
    """把菜单字典组装成树。

    visible_ids 为 None 时构建完整树；给定时只保留这些菜单 —— 关键在于父菜单不在
    可见集合里的子菜单要提升为根节点。原实现会把它挂到一个不在树里的父节点上，
    结果是「有权限的子菜单前端完全看不到」。
    """
    if visible_ids is not None:
        nodes = {mid: menu for mid, menu in menu_dict.items() if mid in visible_ids}
    else:
        nodes = menu_dict

    for menu in nodes.values():
        menu["children"] = []

    tree = []
    for menu in nodes.values():
        parent_id = menu["parent_id"]
        if parent_id and parent_id in nodes:
            nodes[parent_id]["children"].append(menu)
        else:
            # 无父节点，或父节点不可见 —— 都作为根节点，保证不会凭空消失
            tree.append(menu)

    tree.sort(key=lambda m: ((m["sort_order"] if m["sort_order"] is not None else 0), m["id"]))
    return tree


# ---------------------------------------------------------------- 菜单


def list_menu_tree(db: Session, parent_id: Optional[int]) -> list:
    """完整菜单树；给定 parent_id 时只返回该根菜单的子菜单。"""
    tree = _build_tree(_load_menu_dict(db))
    if parent_id is None:
        return tree
    for menu in tree:
        if menu["id"] == parent_id:
            return menu["children"]
    return []


def create_menu(db: Session, request: MenuAddRequest, creator_id: Optional[int]) -> int:
    if request.parent_id and not repo.menu_exists(db, request.parent_id):
        raise BusinessError(f"父菜单（id={request.parent_id}）不存在")
    if request.menu_code and repo.menu_code_taken(db, request.menu_code):
        raise BusinessError(f"菜单代码 {request.menu_code} 已存在")

    menu_id = repo.insert_menu(db, request.model_dump(), creator_id)
    db.commit()
    return menu_id


def update_menu(
    db: Session, menu_id: int, request: MenuUpdateRequest, updater_id: Optional[int]
) -> None:
    if not repo.menu_exists(db, menu_id):
        raise BusinessError("菜单不存在")

    updates = request.model_dump(exclude_unset=True, exclude_none=True)

    if updates.get("parent_id"):
        if updates["parent_id"] == menu_id:
            raise BusinessError("父菜单不能是自己")
        if not repo.menu_exists(db, updates["parent_id"]):
            raise BusinessError(f"父菜单（id={updates['parent_id']}）不存在")

    if updates.get("menu_code") and repo.menu_code_taken(
        db, updates["menu_code"], exclude_id=menu_id
    ):
        raise BusinessError(f"菜单代码 {updates['menu_code']} 已存在")

    if not updates:
        raise BusinessError("没有需要更新的字段")

    updates["updater_id"] = updater_id
    repo.update_menu(db, menu_id, updates)
    db.commit()


def delete_menu(db: Session, menu_id: int) -> None:
    children = repo.count_children(db, menu_id)
    if children:
        raise BusinessError(f"该菜单下还有 {children} 个子菜单，请先删除子菜单")

    deleted = repo.delete_menu(db, menu_id)
    if deleted == 0:
        raise BusinessError("菜单不存在")
    db.commit()


# ---------------------------------------------------------------- 角色授权


def get_role_menu_tree(db: Session, role_id: int) -> list:
    menu_ids = repo.menu_ids_of_role(db, role_id)
    if not menu_ids:
        return []
    return _build_tree(_load_menu_dict(db), visible_ids=menu_ids)


def get_role_menu_tree_for_role_code(db: Session, role_code: Optional[int]) -> list:
    """普通员工菜单直接按 token 中的角色码读取，不能冒用数据库 user_id。"""
    if role_code is None:
        return []
    role_id = role_repo.get_id_by_code(db, role_code)
    if role_id is None:
        return []
    return get_role_menu_tree(db, role_id)


def get_user_menu_tree(db: Session, user_id: int) -> Tuple[list, str]:
    """返回 (菜单树, 提示文案)。"""
    user = user_repo.get_role(db, user_id)
    if user is None:
        raise BusinessError("用户不存在")
    if user.role is None:
        return [], "该用户没有分配角色"

    role_id = role_repo.get_id_by_code(db, user.role)
    if role_id is None:
        return [], f"角色 {user.role} 未在角色表中定义"
    return get_role_menu_tree(db, role_id), "查询菜单成功"


def list_role_permissions(db: Session, role_id: int) -> List[dict]:
    return [
        {
            "id": record.id,
            "role_id": record.role_id,
            "menu_id": record.menu_id,
            "menu_name": record.menu_name,
            "menu_code": record.menu_code,
            "created_at": record.created_at,
        }
        for record in repo.list_role_menus(db, role_id)
    ]


def assign_permissions(
    db: Session, request: MenuPermissionRequest, creator_id: Optional[int]
) -> dict:
    """用给定菜单整体覆盖该角色的授权。"""
    if role_repo.get(db, request.role_id) is None:
        raise BusinessError(f"角色（roles.id={request.role_id}）不存在")

    menu_ids = sorted(set(request.menu_ids))
    if menu_ids:
        existing_ids = repo.existing_menu_ids(db, menu_ids)
        missing = [mid for mid in menu_ids if mid not in existing_ids]
        if missing:
            raise BusinessError(f"菜单不存在: {missing}")

    repo.clear_role_menus(db, request.role_id)
    if menu_ids:
        repo.insert_role_menus(db, request.role_id, menu_ids, creator_id)
    db.commit()
    return {"role_id": request.role_id, "menu_count": len(menu_ids)}
