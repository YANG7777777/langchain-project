"""roles 表的数据访问。只执行 SQL，不提交事务。"""

from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

ROLE_COLUMNS = """
    id, role_name, role_code, role_id, creator_id, updater_id,
    DATE_FORMAT(created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def get(db: Session, role_id: int):
    return db.execute(
        text(f"SELECT {ROLE_COLUMNS} FROM roles WHERE id = :id LIMIT 1"), {"id": role_id}
    ).fetchone()


def get_id_by_code(db: Session, role_code: int) -> Optional[int]:
    record = db.execute(
        text("SELECT id FROM roles WHERE role_code = :role_code LIMIT 1"), {"role_code": role_code}
    ).fetchone()
    return record.id if record else None


def search(db: Session, *, role_id: Optional[int], role_name: Optional[str], limit: int):
    where_clauses = []
    params: dict = {"limit": limit}

    if role_id is not None:
        where_clauses.append("id = :id")
        params["id"] = role_id
    if role_name:
        where_clauses.append("role_name LIKE :role_name")
        params["role_name"] = f"%{role_name}%"

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    return db.execute(
        text(f"SELECT {ROLE_COLUMNS} FROM roles {where_sql} ORDER BY role_code ASC LIMIT :limit"),
        params,
    ).fetchall()


def name_taken(db: Session, role_name: str, exclude_id: Optional[int] = None) -> bool:
    exclude_sql = " AND id != :id" if exclude_id is not None else ""
    row = db.execute(
        text(f"SELECT id FROM roles WHERE role_name = :role_name{exclude_sql} LIMIT 1"),
        {"role_name": role_name, **({"id": exclude_id} if exclude_id is not None else {})},
    ).fetchone()
    return row is not None


def count_children(db: Session, role_id: int) -> int:
    return db.execute(
        text("SELECT COUNT(*) as count FROM roles WHERE role_id = :id"), {"id": role_id}
    ).fetchone().count


def insert(
    db: Session,
    *,
    role_name: str,
    role_code: int,
    role_id: Optional[int],
    creator_id: Optional[int],
) -> int:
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
            "role_name": role_name,
            "role_code": role_code,
            "role_id": role_id,
            "creator_id": creator_id,
            "updater_id": creator_id,
        },
    )
    return result.lastrowid


def update(db: Session, role_id: int, updates: dict) -> None:
    set_sql = ", ".join(f"{field} = :{field}" for field in updates)
    db.execute(
        text(f"UPDATE roles SET {set_sql}, updated_at = NOW() WHERE id = :id"),
        {**updates, "id": role_id},
    )


def delete(db: Session, role_id: int) -> None:
    # 菜单授权记录由外键 ON DELETE CASCADE 级联清理
    db.execute(text("DELETE FROM roles WHERE id = :id"), {"id": role_id})
