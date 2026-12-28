"""menus / role_menus 表的数据访问。只执行 SQL，不提交事务。"""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

MENU_COLUMNS = """
    id, menu_name, menu_code, parent_id, menu_path, menu_icon,
    sort_order, creator_id, updater_id,
    DATE_FORMAT(created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


# ---------------------------------------------------------------- 菜单


def list_menus(db: Session):
    return db.execute(
        text(f"SELECT {MENU_COLUMNS} FROM menus ORDER BY sort_order ASC, id ASC")
    ).fetchall()


def menu_exists(db: Session, menu_id: int) -> bool:
    row = db.execute(
        text("SELECT id FROM menus WHERE id = :id LIMIT 1"), {"id": menu_id}
    ).fetchone()
    return row is not None


def existing_menu_ids(db: Session, menu_ids: List[int]) -> set:
    """一次查出其中真实存在的菜单，避免逐条往数据库里试。"""
    rows = db.execute(
        text("SELECT id FROM menus WHERE id IN :menu_ids").bindparams(
            bindparam("menu_ids", expanding=True)
        ),
        {"menu_ids": menu_ids},
    ).fetchall()
    return {row.id for row in rows}


def menu_code_taken(db: Session, menu_code: str, exclude_id: Optional[int] = None) -> bool:
    exclude_sql = " AND id != :id" if exclude_id is not None else ""
    row = db.execute(
        text(f"SELECT id FROM menus WHERE menu_code = :menu_code{exclude_sql} LIMIT 1"),
        {"menu_code": menu_code, **({"id": exclude_id} if exclude_id is not None else {})},
    ).fetchone()
    return row is not None


def count_children(db: Session, menu_id: int) -> int:
    return db.execute(
        text("SELECT COUNT(*) as count FROM menus WHERE parent_id = :id"), {"id": menu_id}
    ).fetchone().count


def insert_menu(db: Session, values: dict, creator_id: Optional[int]) -> int:
    # id 交给 AUTO_INCREMENT，原先手工算 MAX(id)+1 并发下会主键冲突
    now = datetime.now()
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
            **values,
            "creator_id": creator_id,
            "updater_id": creator_id,
            "created_at": now,
            "updated_at": now,
        },
    )
    return result.lastrowid


def update_menu(db: Session, menu_id: int, updates: dict) -> None:
    set_sql = ", ".join(f"{field} = :{field}" for field in updates)
    db.execute(
        text(f"UPDATE menus SET {set_sql}, updated_at = NOW() WHERE id = :id"),
        {**updates, "id": menu_id},
    )


def delete_menu(db: Session, menu_id: int) -> int:
    """返回删除的行数。角色授权记录由外键 ON DELETE CASCADE 级联清理。"""
    return db.execute(text("DELETE FROM menus WHERE id = :id"), {"id": menu_id}).rowcount


# ---------------------------------------------------------------- 角色授权


def menu_ids_of_role(db: Session, role_id: int) -> set:
    rows = db.execute(
        text("SELECT menu_id FROM role_menus WHERE role_id = :role_id"), {"role_id": role_id}
    ).fetchall()
    return {row.menu_id for row in rows}


def list_role_menus(db: Session, role_id: int):
    return db.execute(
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


def clear_role_menus(db: Session, role_id: int) -> None:
    db.execute(text("DELETE FROM role_menus WHERE role_id = :role_id"), {"role_id": role_id})


def insert_role_menus(
    db: Session, role_id: int, menu_ids: List[int], creator_id: Optional[int]
) -> None:
    # 批量插入，id 交给 AUTO_INCREMENT。原先在循环里逐条算 MAX(id)+1，
    # 既慢又会在并发下主键冲突。
    now = datetime.now()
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
                "role_id": role_id,
                "menu_id": menu_id,
                "creator_id": creator_id,
                "updater_id": creator_id,
                "created_at": now,
                "updated_at": now,
            }
            for menu_id in menu_ids
        ],
    )
