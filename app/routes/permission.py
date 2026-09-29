from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import bindparam, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.dependencies.database import get_db
from app.utils.response import fail, fail_internal, ok

router = APIRouter(tags=["Permission"])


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


MENU_COLUMNS = """
    id, menu_name, menu_code, parent_id, menu_path, menu_icon,
    sort_order, creator_id, updater_id,
    DATE_FORMAT(created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def _load_menu_dict(db: Session) -> dict:
    records = db.execute(
        text(f"SELECT {MENU_COLUMNS} FROM menus ORDER BY sort_order ASC, id ASC")
    ).fetchall()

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
        for record in records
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
    for menu_id, menu in nodes.items():
        parent_id = menu["parent_id"]
        if parent_id and parent_id in nodes:
            nodes[parent_id]["children"].append(menu)
        else:
            # 无父节点，或父节点不可见 —— 都作为根节点，保证不会凭空消失
            tree.append(menu)

    tree.sort(key=lambda m: ((m["sort_order"] if m["sort_order"] is not None else 0), m["id"]))
    return tree


@router.get("/menus/all")
async def menus_all(parent_id: Optional[int] = None, db: Session = Depends(get_db)):
    try:
        tree = _build_tree(_load_menu_dict(db))

        if parent_id is not None:
            for menu in tree:
                if menu["id"] == parent_id:
                    return ok(menu["children"], "查询菜单成功")
            return ok([], "查询菜单成功")

        return ok(tree, "查询菜单成功")

    except SQLAlchemyError as e:
        return fail_internal(e, "查询菜单")
    except Exception as e:
        return fail_internal(e, "查询菜单")


@router.post("/menus/add")
async def menus_add(
    request: MenuAddRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        if request.parent_id:
            parent = db.execute(
                text("SELECT id FROM menus WHERE id = :id LIMIT 1"), {"id": request.parent_id}
            ).fetchone()
            if parent is None:
                return fail(f"父菜单（id={request.parent_id}）不存在")

        if request.menu_code:
            exists = db.execute(
                text("SELECT id FROM menus WHERE menu_code = :menu_code LIMIT 1"),
                {"menu_code": request.menu_code},
            ).fetchone()
            if exists:
                return fail(f"菜单代码 {request.menu_code} 已存在")

        # id 交给 AUTO_INCREMENT，原先手工算 MAX(id)+1 并发下会主键冲突
        result = db.execute(
            text(
                """
                INSERT INTO menus (menu_name, menu_code, parent_id, menu_path, menu_icon,
                                   sort_order, creator_id, updater_id, created_at, updated_at)
                VALUES (:menu_name, :menu_code, :parent_id, :menu_path, :menu_icon,
                        :sort_order, :creator_id, :updater_id, :created_at, :updated_at)
                """
            ),
            {
                "menu_name": request.menu_name,
                "menu_code": request.menu_code,
                "parent_id": request.parent_id,
                "menu_path": request.menu_path,
                "menu_icon": request.menu_icon,
                "sort_order": request.sort_order,
                "creator_id": creator_id,
                "updater_id": creator_id,
                "created_at": datetime.now(),
                "updated_at": datetime.now(),
            },
        )
        db.commit()

        return ok({"id": result.lastrowid}, "新增菜单成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "新增菜单")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "新增菜单")


@router.put("/menus/update/{id}")
async def menus_update(
    id: int,
    request: MenuUpdateRequest,
    updater_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        existing = db.execute(
            text("SELECT id FROM menus WHERE id = :id LIMIT 1"), {"id": id}
        ).fetchone()
        if existing is None:
            return fail("菜单不存在")

        updates = {
            field: value
            for field, value in request.model_dump().items()
            if field in request.model_fields_set and value is not None
        }

        if updates.get("parent_id"):
            if updates["parent_id"] == id:
                return fail("父菜单不能是自己")
            parent = db.execute(
                text("SELECT id FROM menus WHERE id = :id LIMIT 1"), {"id": updates["parent_id"]}
            ).fetchone()
            if parent is None:
                return fail(f"父菜单（id={updates['parent_id']}）不存在")

        if updates.get("menu_code"):
            conflict = db.execute(
                text("SELECT id FROM menus WHERE menu_code = :menu_code AND id != :id LIMIT 1"),
                {"menu_code": updates["menu_code"], "id": id},
            ).fetchone()
            if conflict:
                return fail(f"菜单代码 {updates['menu_code']} 已存在")

        if not updates:
            return fail("没有需要更新的字段")

        updates["updater_id"] = updater_id
        set_sql = ", ".join(f"{field} = :{field}" for field in updates)
        db.execute(
            text(f"UPDATE menus SET {set_sql}, updated_at = NOW() WHERE id = :id"),
            {**updates, "id": id},
        )
        db.commit()

        return ok({"id": id}, "修改菜单成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "修改菜单")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "修改菜单")


@router.delete("/menus/delete/{id}")
async def menus_delete(id: int, db: Session = Depends(get_db)):
    try:
        children = db.execute(
            text("SELECT COUNT(*) as count FROM menus WHERE parent_id = :id"), {"id": id}
        ).fetchone().count
        if children:
            return fail(f"该菜单下还有 {children} 个子菜单，请先删除子菜单")

        # 角色授权记录由外键 ON DELETE CASCADE 级联清理
        result = db.execute(text("DELETE FROM menus WHERE id = :id"), {"id": id})
        db.commit()

        if result.rowcount == 0:
            return fail("菜单不存在")

        return ok({"id": id}, "删除菜单成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除菜单")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除菜单")


@router.get("/menus/by-role/{role_id}")
async def get_menus_by_role(role_id: int, db: Session = Depends(get_db)):
    try:
        rows = db.execute(
            text("SELECT menu_id FROM role_menus WHERE role_id = :role_id"), {"role_id": role_id}
        ).fetchall()
        menu_ids = {row.menu_id for row in rows}

        if not menu_ids:
            return ok([], "查询菜单成功")

        return ok(_build_tree(_load_menu_dict(db), visible_ids=menu_ids), "查询菜单成功")

    except SQLAlchemyError as e:
        return fail_internal(e, "查询菜单")
    except Exception as e:
        return fail_internal(e, "查询菜单")


@router.post("/permissions/assign")
async def assign_permissions(
    request: MenuPermissionRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        role = db.execute(
            text("SELECT id FROM roles WHERE id = :id LIMIT 1"), {"id": request.role_id}
        ).fetchone()
        if role is None:
            return fail(f"角色（roles.id={request.role_id}）不存在")

        menu_ids = sorted(set(request.menu_ids))

        if menu_ids:
            # 一次查出所有合法菜单，避免逐条往数据库里试
            rows = db.execute(
                text("SELECT id FROM menus WHERE id IN :menu_ids").bindparams(
                    bindparam("menu_ids", expanding=True)
                ),
                {"menu_ids": menu_ids},
            ).fetchall()
            existing_ids = {row.id for row in rows}
            missing = [mid for mid in menu_ids if mid not in existing_ids]
            if missing:
                return fail(f"菜单不存在: {missing}")

        db.execute(
            text("DELETE FROM role_menus WHERE role_id = :role_id"), {"role_id": request.role_id}
        )

        if menu_ids:
            now = datetime.now()
            # 批量插入，id 交给 AUTO_INCREMENT。原先在循环里逐条算 MAX(id)+1，
            # 既慢又会在并发下主键冲突。
            db.execute(
                text(
                    """
                    INSERT INTO role_menus (role_id, menu_id, creator_id, updater_id,
                                            created_at, updated_at)
                    VALUES (:role_id, :menu_id, :creator_id, :updater_id, :created_at, :updated_at)
                    """
                ),
                [
                    {
                        "role_id": request.role_id,
                        "menu_id": menu_id,
                        "creator_id": creator_id,
                        "updater_id": creator_id,
                        "created_at": now,
                        "updated_at": now,
                    }
                    for menu_id in menu_ids
                ],
            )

        db.commit()

        return ok(
            {"role_id": request.role_id, "menu_count": len(menu_ids)}, "分配菜单权限成功"
        )

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "分配菜单权限")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "分配菜单权限")


@router.get("/permissions/by-role/{role_id}")
async def get_permissions_by_role(role_id: int, db: Session = Depends(get_db)):
    try:
        records = db.execute(
            text(
                """
                SELECT rm.id, rm.role_id, rm.menu_id, m.menu_name, m.menu_code,
                       DATE_FORMAT(rm.created_at, '%Y-%m-%d %H:%i:%s') as created_at
                FROM role_menus rm
                INNER JOIN menus m ON rm.menu_id = m.id
                WHERE rm.role_id = :role_id
                ORDER BY rm.id ASC
                """
            ),
            {"role_id": role_id},
        ).fetchall()

        return ok(
            [
                {
                    "id": record.id,
                    "role_id": record.role_id,
                    "menu_id": record.menu_id,
                    "menu_name": record.menu_name,
                    "menu_code": record.menu_code,
                    "created_at": record.created_at,
                }
                for record in records
            ],
            "查询角色权限成功",
        )

    except SQLAlchemyError as e:
        return fail_internal(e, "查询角色权限")
    except Exception as e:
        return fail_internal(e, "查询角色权限")


@router.get("/menus/current")
async def get_current_user_menus(
    user_id: int = Query(..., ge=1, description="当前登录用户 ID"),
    db: Session = Depends(get_db),
):
    """根据用户 ID 获取其角色对应的菜单。必须传 user_id，避免无参泄露全部菜单。"""
    try:
        user = db.execute(
            text("SELECT role FROM users WHERE id = :user_id LIMIT 1"), {"user_id": user_id}
        ).fetchone()
        if user is None:
            return fail("用户不存在")
        if user.role is None:
            return ok([], "该用户没有分配角色")

        role = db.execute(
            text("SELECT id FROM roles WHERE role_code = :role_code LIMIT 1"),
            {"role_code": user.role},
        ).fetchone()
        if role is None:
            return ok([], f"角色 {user.role} 未在角色表中定义")

        return await get_menus_by_role(role.id, db)

    except SQLAlchemyError as e:
        return fail_internal(e, "查询菜单")
    except Exception as e:
        return fail_internal(e, "查询菜单")
