from typing import Optional

import bcrypt
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.constants import (
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
    ROLE_SUPER_ADMIN,
    get_role_name,
)
from app.dependencies.database import get_db
from app.schemas.models import UserAddRequest, UserUpdateRequest
from app.utils.response import fail, fail_internal, ok, page

router = APIRouter(tags=["Users"])

USER_COLUMNS = """
    u.id, u.username, u.email, u.role,
    e.id as employee_id, e.name as employee_name,
    DATE_FORMAT(u.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(u.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""

USER_JOINS = """
    FROM users u
    LEFT JOIN employees e ON e.user_id = u.id
"""


def _row_to_user(record) -> dict:
    return {
        "id": record.id,
        "username": record.username,
        "email": record.email,
        "role": record.role,
        "role_name": get_role_name(record.role),
        "employee_id": record.employee_id,
        "employee_name": record.employee_name,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _fetch_user(db: Session, user_id: int) -> Optional[dict]:
    record = db.execute(
        text(f"SELECT {USER_COLUMNS} {USER_JOINS} WHERE u.id = :id LIMIT 1"), {"id": user_id}
    ).fetchone()
    return _row_to_user(record) if record else None


def _hash_password(raw: str) -> str:
    # bcrypt 上限是 72 字节而不是 72 字符，中文密码按字符截断会超限报错
    return bcrypt.hashpw(raw.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


# 获取用户详情
@router.get("/users/detail/{id}")
async def users_detail(id: int, db: Session = Depends(get_db)):
    try:
        user = _fetch_user(db, id)
        if user is None:
            return fail("用户不存在")
        return ok(user, "查询用户详情成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询用户详情")
    except Exception as e:
        return fail_internal(e, "查询用户详情")


# 获取所有用户（支持按 id / username / employee_name / role 过滤，分页）
@router.get("/users/all")
async def users_all(
    id: Optional[int] = None,
    username: Optional[str] = None,
    employee_name: Optional[str] = Query(None, description="员工姓名（用户名）模糊搜索"),
    role: Optional[int] = Query(None, ge=0),
    page_: int = Query(1, ge=1, alias="page", description="页码"),
    current: Optional[int] = Query(None, ge=1, description="页码（与 page 等价）"),
    pageSize: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX, description="每页条数"),
    db: Session = Depends(get_db),
):
    try:
        current_page = current or page_
        where_clauses = []
        params: dict = {}

        if id is not None:
            where_clauses.append("u.id = :id")
            params["id"] = id
        if username:
            where_clauses.append("u.username LIKE :username")
            params["username"] = f"%{username}%"
        if employee_name:
            where_clauses.append("e.name LIKE :employee_name")
            params["employee_name"] = f"%{employee_name}%"
        if role is not None:
            where_clauses.append("u.role = :role")
            params["role"] = role

        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        total = db.execute(
            text(f"SELECT COUNT(*) as total {USER_JOINS} {where_sql}"), params
        ).fetchone().total

        params["limit"] = pageSize
        params["offset"] = (current_page - 1) * pageSize
        records = db.execute(
            text(
                f"SELECT {USER_COLUMNS} {USER_JOINS} {where_sql} "
                "ORDER BY u.id ASC LIMIT :limit OFFSET :offset"
            ),
            params,
        ).fetchall()

        return page(
            [_row_to_user(r) for r in records], total, current_page, pageSize, "查询用户列表成功"
        )

    except SQLAlchemyError as e:
        return fail_internal(e, "查询用户列表")
    except Exception as e:
        return fail_internal(e, "查询用户列表")


# 新增用户
@router.post("/users/add")
async def users_add(request: UserAddRequest, db: Session = Depends(get_db)):
    try:
        # 用户名和邮箱都是唯一索引，原先只查了邮箱，用户名重复会直接抛数据库异常
        for column, value, label in (
            ("username", request.username, "用户名"),
            ("email", request.email, "邮箱"),
        ):
            exists = db.execute(
                text(f"SELECT id FROM users WHERE {column} = :value LIMIT 1"), {"value": value}
            ).fetchone()
            if exists:
                return fail(f"{label} {value} 已存在")

        result = db.execute(
            text(
                """
                INSERT INTO users (username, password, email, role, created_at, updated_at)
                VALUES (:username, :password, :email, :role, NOW(), NOW())
                """
            ),
            {
                "username": request.username,
                "password": _hash_password(request.password),
                "email": request.email,
                "role": request.role,
            },
        )
        db.commit()

        return ok(_fetch_user(db, result.lastrowid), "新增用户成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "新增用户")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "新增用户")


# 修改用户
@router.put("/users/update/{id}")
async def users_update(id: int, request: UserUpdateRequest, db: Session = Depends(get_db)):
    try:
        existing = db.execute(
            text("SELECT id, role FROM users WHERE id = :id LIMIT 1"), {"id": id}
        ).fetchone()
        if existing is None:
            return fail("用户不存在")

        updates: dict = {}
        if request.username is not None:
            conflict = db.execute(
                text("SELECT id FROM users WHERE username = :username AND id != :id LIMIT 1"),
                {"username": request.username, "id": id},
            ).fetchone()
            if conflict:
                return fail(f"用户名 {request.username} 已存在")
            updates["username"] = request.username

        if request.email is not None:
            conflict = db.execute(
                text("SELECT id FROM users WHERE email = :email AND id != :id LIMIT 1"),
                {"email": request.email, "id": id},
            ).fetchone()
            if conflict:
                return fail(f"邮箱 {request.email} 已存在")
            updates["email"] = request.email

        if request.password is not None:
            updates["password"] = _hash_password(request.password)

        if request.role is not None:
            # 不允许把最后一个超管降级，否则没人能再管理系统
            if existing.role == ROLE_SUPER_ADMIN and request.role != ROLE_SUPER_ADMIN:
                remaining = db.execute(
                    text("SELECT COUNT(*) as count FROM users WHERE role = :role AND id != :id"),
                    {"role": ROLE_SUPER_ADMIN, "id": id},
                ).fetchone().count
                if remaining == 0:
                    return fail("系统至少需要保留一个超管，不能降级最后一个超管")
            updates["role"] = request.role

        if not updates:
            return fail("没有需要更新的字段")

        set_sql = ", ".join(f"{field} = :{field}" for field in updates)
        db.execute(
            text(f"UPDATE users SET {set_sql}, updated_at = NOW() WHERE id = :id"),
            {**updates, "id": id},
        )
        # 账号邮箱变更时同步员工档案的邮箱，避免两张表的邮箱长期不一致
        if "email" in updates:
            db.execute(
                text("UPDATE employees SET email = :email, updated_at = NOW() WHERE user_id = :id"),
                {"email": updates["email"], "id": id},
            )
        db.commit()

        # 返回库里的真实值，原先是回显请求体，没传的字段会返回 null
        return ok(_fetch_user(db, id), "修改用户成功")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "修改用户")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "修改用户")


# 删除用户
@router.delete("/users/delete/{id}")
async def users_delete(id: int, db: Session = Depends(get_db)):
    try:
        existing = db.execute(
            text("SELECT id, role FROM users WHERE id = :id LIMIT 1"), {"id": id}
        ).fetchone()
        if existing is None:
            return fail("用户不存在")

        if existing.role == ROLE_SUPER_ADMIN:
            remaining = db.execute(
                text("SELECT COUNT(*) as count FROM users WHERE role = :role AND id != :id"),
                {"role": ROLE_SUPER_ADMIN, "id": id},
            ).fetchone().count
            if remaining == 0:
                return fail("系统至少需要保留一个超管，不能删除最后一个超管")

        linked = db.execute(
            text("SELECT id, name FROM employees WHERE user_id = :id LIMIT 1"), {"id": id}
        ).fetchone()

        # employees.user_id 外键是 ON DELETE SET NULL，员工档案会保留但失去登录账号
        db.execute(text("DELETE FROM users WHERE id = :id"), {"id": id})
        db.commit()

        message = "删除用户成功"
        if linked:
            message += f"（员工「{linked.name}」的档案已保留，但不再有登录账号）"
        return ok({"id": id, "employee_id": linked.id if linked else None}, message)

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除用户")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除用户")
