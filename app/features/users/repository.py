"""users 表的数据访问。只执行 SQL，不提交事务。"""

from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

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


def get_detail(db: Session, user_id: int):
    """账号 + 关联员工信息，用于接口返回。"""
    return db.execute(
        text(f"SELECT {USER_COLUMNS} {USER_JOINS} WHERE u.id = :id LIMIT 1"), {"id": user_id}
    ).fetchone()


def get_role(db: Session, user_id: int):
    return db.execute(
        text("SELECT id, role FROM users WHERE id = :id LIMIT 1"), {"id": user_id}
    ).fetchone()


def get_credentials(db: Session, username: str):
    """登录校验用，唯一会取出密码哈希的查询。"""
    return db.execute(
        text(
            "SELECT id, username, password, email, role FROM users "
            "WHERE username = :username LIMIT 1"
        ),
        {"username": username},
    ).fetchone()


def search(
    db: Session,
    *,
    user_id: Optional[int],
    username: Optional[str],
    employee_name: Optional[str],
    role: Optional[int],
    limit: int,
    offset: int,
):
    where_clauses = []
    params: dict = {}

    if user_id is not None:
        where_clauses.append("u.id = :id")
        params["id"] = user_id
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

    rows = db.execute(
        text(
            f"SELECT {USER_COLUMNS} {USER_JOINS} {where_sql} "
            "ORDER BY u.id ASC LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def _taken(db: Session, column: str, value: str, exclude_id: Optional[int]) -> bool:
    # column 只由下面两个函数传入固定值，不存在拼接注入
    exclude_sql = " AND id != :id" if exclude_id is not None else ""
    row = db.execute(
        text(f"SELECT id FROM users WHERE {column} = :value{exclude_sql} LIMIT 1"),
        {"value": value, **({"id": exclude_id} if exclude_id is not None else {})},
    ).fetchone()
    return row is not None


def username_taken(db: Session, username: str, exclude_id: Optional[int] = None) -> bool:
    return _taken(db, "username", username, exclude_id)


def email_taken(db: Session, email: str, exclude_id: Optional[int] = None) -> bool:
    return _taken(db, "email", email, exclude_id)


def count_by_role(db: Session, role_code: int, exclude_id: Optional[int] = None) -> int:
    exclude_sql = " AND id != :id" if exclude_id is not None else ""
    return db.execute(
        text(f"SELECT COUNT(*) as count FROM users WHERE role = :role{exclude_sql}"),
        {"role": role_code, **({"id": exclude_id} if exclude_id is not None else {})},
    ).fetchone().count


def insert(db: Session, *, username: str, password_hash: str, email: str, role: int) -> int:
    result = db.execute(
        text(
            """
            INSERT INTO users (username, password, email, role, created_at, updated_at)
            VALUES (:username, :password, :email, :role, NOW(), NOW())
            """
        ),
        {"username": username, "password": password_hash, "email": email, "role": role},
    )
    return result.lastrowid


def update(db: Session, user_id: int, updates: dict) -> None:
    set_sql = ", ".join(f"{field} = :{field}" for field in updates)
    db.execute(
        text(f"UPDATE users SET {set_sql}, updated_at = NOW() WHERE id = :id"),
        {**updates, "id": user_id},
    )


def delete(db: Session, user_id: int) -> None:
    db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})
