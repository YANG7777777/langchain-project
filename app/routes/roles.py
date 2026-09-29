from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.constants import PAGE_SIZE_MAX
from app.dependencies.database import get_db
from app.utils.response import fail, fail_internal, ok

router = APIRouter(tags=["Roles"])


class RoleAddRequest(BaseModel):
    role_name: str = Field(..., min_length=1, max_length=50, description="角色名称")
    # role_code 是 users.role 的关联键，必须唯一
    role_code: int = Field(..., ge=0, description="角色代码，users.role 关联该字段")
    role_id: Optional[int] = Field(None, ge=1, description="父角色ID，关联角色表")


class RoleUpdateRequest(BaseModel):
    role_name: Optional[str] = Field(None, min_length=1, max_length=50, description="角色名称")
    role_id: Optional[int] = Field(None, ge=1, description="父角色ID，关联角色表")


ROLE_COLUMNS = """
    id, role_name, role_code, role_id, creator_id, updater_id,
    DATE_FORMAT(created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def _row_to_role(record) -> dict:
    return {
        "id": record.id,
        "role_name": record.role_name,
        "role_code": record.role_code,
        "role_id": record.role_id,
        "creator_id": record.creator_id,
        "updater_id": record.updater_id,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _fetch_role(db: Session, role_id: int) -> Optional[dict]:
    record = db.execute(
        text(f"SELECT {ROLE_COLUMNS} FROM roles WHERE id = :id LIMIT 1"), {"id": role_id}
    ).fetchone()
    return _row_to_role(record) if record else None


# 获取所有角色
@router.get("/roles/all")
async def roles_all(
    id: Optional[int] = None,
    role_name: Optional[str] = None,
    limit: int = Query(PAGE_SIZE_MAX, ge=1, le=PAGE_SIZE_MAX),
    db: Session = Depends(get_db),
):
    try:
        where_clauses = []
        params: dict = {}

        if id is not None:
            where_clauses.append("id = :id")
            params["id"] = id
        if role_name:
            where_clauses.append("role_name LIKE :role_name")
            params["role_name"] = f"%{role_name}%"

        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
        params["limit"] = limit

        records = db.execute(
            text(f"SELECT {ROLE_COLUMNS} FROM roles {where_sql} ORDER BY role_code ASC LIMIT :limit"),
            params,
        ).fetchall()

        # 角色数量有限，保持返回数组的既有形状不变
        return ok([_row_to_role(r) for r in records], "查询角色列表成功")

    except SQLAlchemyError as e:
        return fail_internal(e, "查询角色列表")
    except Exception as e:
        return fail_internal(e, "查询角色列表")


# 获取角色详情
@router.get("/roles/detail/{id}")
async def roles_detail(id: int, db: Session = Depends(get_db)):
    try:
        role = _fetch_role(db, id)
        if role is None:
            return fail("角色不存在")
        return ok(role, "查询角色详情成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询角色详情")
    except Exception as e:
        return fail_internal(e, "查询角色详情")


# 新增角色
@router.post("/roles/add")
async def roles_add(
    request: RoleAddRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        # role_code 决定了 users.role 能匹配到哪个角色，重复会让整个权限体系错乱
        for column, value, label in (
            ("role_code", request.role_code, "角色代码"),
            ("role_name", request.role_name, "角色名称"),
        ):
            exists = db.execute(
                text(f"SELECT id FROM roles WHERE {column} = :value LIMIT 1"), {"value": value}
            ).fetchone()
            if exists:
                return fail(f"{label} {value} 已存在")

        if request.role_id is not None and _fetch_role(db, request.role_id) is None:
            return fail(f"父角色（roles.id={request.role_id}）不存在")

        # id 交给 AUTO_INCREMENT，原先手工算 MAX(id)+1 并发下会主键冲突
        result = db.execute(
            text(
                """
                INSERT INTO roles (role_name, role_code, role_id, creator_id, updater_id,
                                   created_at, updated_at)
                VALUES (:role_name, :role_code, :role_id, :creator_id, :updater_id, NOW(), NOW())
                """
            ),
            {
                "role_name": request.role_name,
                "role_code": request.role_code,
                "role_id": request.role_id,
                "creator_id": creator_id,
                # 原先写的是 creator_id + 1
                "updater_id": creator_id,
            },
        )
        db.commit()

        return ok(_fetch_role(db, result.lastrowid), "新增角色成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "新增角色")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "新增角色")


# 修改角色
@router.put("/roles/update/{id}")
async def roles_update(
    id: int,
    request: RoleUpdateRequest,
    updater_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        if _fetch_role(db, id) is None:
            return fail("角色不存在")

        updates: dict = {}
        if request.role_name is not None:
            conflict = db.execute(
                text("SELECT id FROM roles WHERE role_name = :role_name AND id != :id LIMIT 1"),
                {"role_name": request.role_name, "id": id},
            ).fetchone()
            if conflict:
                return fail(f"角色名称 {request.role_name} 已存在")
            updates["role_name"] = request.role_name

        if request.role_id is not None:
            if request.role_id == id:
                return fail("父角色不能是自己")
            if _fetch_role(db, request.role_id) is None:
                return fail(f"父角色（roles.id={request.role_id}）不存在")
            updates["role_id"] = request.role_id

        if not updates:
            return fail("没有需要更新的字段")

        updates["updater_id"] = updater_id
        set_sql = ", ".join(f"{field} = :{field}" for field in updates)
        db.execute(
            text(f"UPDATE roles SET {set_sql}, updated_at = NOW() WHERE id = :id"),
            {**updates, "id": id},
        )
        db.commit()

        return ok(_fetch_role(db, id), "修改角色成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "修改角色")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "修改角色")


# 删除角色
@router.delete("/roles/delete/{id}")
async def roles_delete(id: int, db: Session = Depends(get_db)):
    try:
        role = _fetch_role(db, id)
        if role is None:
            return fail("角色不存在")

        # 删掉还有人在用的角色，会让这些账号的角色名查不出来
        in_use = db.execute(
            text("SELECT COUNT(*) as count FROM users WHERE role = :role_code"),
            {"role_code": role["role_code"]},
        ).fetchone().count
        if in_use:
            return fail(f"该角色下还有 {in_use} 个账号，请先调整这些账号的角色")

        children = db.execute(
            text("SELECT COUNT(*) as count FROM roles WHERE role_id = :id"), {"id": id}
        ).fetchone().count
        if children:
            return fail(f"该角色下还有 {children} 个子角色，请先处理子角色")

        # 菜单授权记录由外键 ON DELETE CASCADE 级联清理
        db.execute(text("DELETE FROM roles WHERE id = :id"), {"id": id})
        db.commit()

        return ok({"id": id}, "删除角色成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除角色")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除角色")
