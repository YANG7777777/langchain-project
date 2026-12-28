"""departments 表的数据访问。只执行 SQL，不提交事务。"""

from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

DEPT_COLUMNS = """
    id, dept_name, dept_code, parent_id, parent_name, creator_id, updater_id,
    DATE_FORMAT(created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def get(db: Session, dept_id: int):
    return db.execute(
        text(f"SELECT {DEPT_COLUMNS} FROM departments WHERE id = :id LIMIT 1"),
        {"id": dept_id},
    ).fetchone()


def get_by_code(db: Session, dept_code: str):
    return db.execute(
        text("SELECT id, dept_name FROM departments WHERE dept_code = :code LIMIT 1"),
        {"code": dept_code},
    ).fetchone()


def search(db: Session, *, dept_id: Optional[int], dept_name: Optional[str]):
    where_clauses = []
    params: dict = {}

    if dept_id is not None:
        where_clauses.append("id = :id")
        params["id"] = dept_id
    if dept_name is not None:
        where_clauses.append("dept_name LIKE :dept_name")
        params["dept_name"] = f"%{dept_name}%"

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    return db.execute(
        text(f"SELECT {DEPT_COLUMNS} FROM departments {where_sql} ORDER BY id ASC"), params
    ).fetchall()


def _taken(db: Session, column: str, value: str, exclude_id: Optional[int]) -> bool:
    # column 只由下面两个函数传入固定值，不存在拼接注入
    exclude_sql = " AND id != :id" if exclude_id is not None else ""
    row = db.execute(
        text(f"SELECT id FROM departments WHERE {column} = :value{exclude_sql} LIMIT 1"),
        {"value": value, **({"id": exclude_id} if exclude_id is not None else {})},
    ).fetchone()
    return row is not None


def code_taken(db: Session, dept_code: str, exclude_id: Optional[int] = None) -> bool:
    return _taken(db, "dept_code", dept_code, exclude_id)


def name_taken(db: Session, dept_name: str, exclude_id: Optional[int] = None) -> bool:
    return _taken(db, "dept_name", dept_name, exclude_id)


def count_children(db: Session, dept_id: int) -> int:
    return db.execute(
        text("SELECT COUNT(*) as count FROM departments WHERE parent_id = :id"), {"id": dept_id}
    ).fetchone().count


def insert(
    db: Session,
    *,
    dept_name: str,
    dept_code: Optional[str],
    parent_id: Optional[int],
    parent_name: Optional[str],
    creator_id: Optional[int],
) -> int:
    result = db.execute(
        text(
            """
            INSERT INTO departments
                (dept_name, dept_code, parent_id, parent_name, creator_id, updater_id, created_at, updated_at)
            VALUES
                (:dept_name, :dept_code, :parent_id, :parent_name, :creator_id, :updater_id, NOW(), NOW())
            """
        ),
        {
            "dept_name": dept_name,
            "dept_code": dept_code,
            "parent_id": parent_id,
            "parent_name": parent_name,
            "creator_id": creator_id,
            "updater_id": creator_id,
        },
    )
    return result.lastrowid


def update(db: Session, dept_id: int, updates: dict) -> None:
    set_sql = ", ".join(f"{field} = :{field}" for field in updates)
    db.execute(
        text(f"UPDATE departments SET {set_sql}, updated_at = NOW() WHERE id = :id"),
        {**updates, "id": dept_id},
    )


def delete(db: Session, dept_id: int) -> None:
    db.execute(text("DELETE FROM departments WHERE id = :id"), {"id": dept_id})
