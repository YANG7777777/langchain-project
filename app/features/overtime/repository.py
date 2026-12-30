"""overtime_requests 表的数据访问。只执行 SQL，不提交事务。

表里的 user_id 列引用的是 employees.id，函数参数统一叫 employee_id。
"""

from datetime import date, time
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.constants import APPROVAL_APPROVED, APPROVAL_PENDING

OVERTIME_COLUMNS = """
    otr.id, otr.user_id, otr.user_name,
    DATE_FORMAT(otr.overtime_date, '%Y-%m-%d') as overtime_date,
    otr.start_time, otr.end_time, otr.reason, otr.status,
    DATE_FORMAT(otr.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(otr.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def get_detail(db: Session, request_id: int):
    """格式化后的申请，用于接口返回。"""
    return db.execute(
        text(f"SELECT {OVERTIME_COLUMNS} FROM overtime_requests otr WHERE otr.id = :id"),
        {"id": request_id},
    ).first()


def get_status(db: Session, request_id: int):
    return db.execute(
        text("SELECT id, status FROM overtime_requests WHERE id = :id LIMIT 1"),
        {"id": request_id},
    ).fetchone()


def search(
    db: Session,
    *,
    request_id: Optional[int],
    employee_id: Optional[int],
    user_name: Optional[str],
    status: Optional[int],
    limit: int,
    offset: int,
):
    where_clauses = []
    params: dict = {}

    if request_id is not None:
        where_clauses.append("otr.id = :id")
        params["id"] = request_id
    if employee_id is not None:
        where_clauses.append("otr.user_id = :employee_id")
        params["employee_id"] = employee_id
    if user_name:
        where_clauses.append("otr.user_name LIKE :user_name")
        params["user_name"] = f"%{user_name}%"
    if status is not None:
        where_clauses.append("otr.status = :status")
        params["status"] = status

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    total = db.execute(
        text(f"SELECT COUNT(*) as total FROM overtime_requests otr{where_sql}"), params
    ).fetchone().total

    rows = db.execute(
        text(
            f"SELECT {OVERTIME_COLUMNS} FROM overtime_requests otr {where_sql} "
            "ORDER BY otr.created_at DESC, otr.id DESC LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def has_active_on_date(db: Session, employee_id: int, overtime_date: date) -> bool:
    """该员工当天是否已有待审批或已批准的加班。"""
    row = db.execute(
        text(
            "SELECT id FROM overtime_requests WHERE user_id = :employee_id "
            "AND overtime_date = :overtime_date AND status IN (:pending, :approved) LIMIT 1"
        ),
        {
            "employee_id": employee_id,
            "overtime_date": overtime_date,
            "pending": APPROVAL_PENDING,
            "approved": APPROVAL_APPROVED,
        },
    ).fetchone()
    return row is not None


def insert(
    db: Session,
    *,
    employee_id: int,
    employee_name: str,
    overtime_date: date,
    start_time: time,
    end_time: time,
    reason: Optional[str],
) -> int:
    result = db.execute(
        text(
            """
            INSERT INTO overtime_requests
                (user_id, user_name, overtime_date, start_time, end_time, reason, status,
                 created_at, updated_at)
            VALUES
                (:user_id, :user_name, :overtime_date, :start_time, :end_time, :reason, :status,
                 NOW(), NOW())
            """
        ),
        {
            "user_id": employee_id,
            "user_name": employee_name,
            "overtime_date": overtime_date,
            "start_time": start_time,
            "end_time": end_time,
            "reason": reason,
            "status": APPROVAL_PENDING,
        },
    )
    return result.lastrowid


def approve_pending(db: Session, request_id: int, status: int) -> int:
    """写入审批结果，仅对仍处于待审批的申请生效。"""
    return db.execute(
        text(
            "UPDATE overtime_requests SET status = :status, updated_at = NOW() "
            "WHERE id = :id AND status = :pending"
        ),
        {"status": status, "id": request_id, "pending": APPROVAL_PENDING},
    ).rowcount


def delete(db: Session, request_id: int) -> int:
    """返回删除的行数。"""
    return db.execute(
        text("DELETE FROM overtime_requests WHERE id = :id"), {"id": request_id}
    ).rowcount
