"""leave_applications 表的数据访问。只执行 SQL，不提交事务。"""

from datetime import date
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.constants import APPROVAL_APPROVED, APPROVAL_PENDING

LEAVE_COLUMNS = """
    la.id, la.employee_id, la.employee_name, la.leave_type,
    DATE_FORMAT(la.start_date, '%Y-%m-%d') as start_date,
    DATE_FORMAT(la.end_date, '%Y-%m-%d') as end_date,
    la.reason, la.status, la.approver_id, la.approver_name,
    DATE_FORMAT(la.approved_at, '%Y-%m-%d %H:%i:%s') as approved_at,
    DATE_FORMAT(la.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(la.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def get_detail(db: Session, leave_id: int):
    """格式化后的申请，用于接口返回。"""
    return db.execute(
        text(f"SELECT {LEAVE_COLUMNS} FROM leave_applications la WHERE la.id = :id"),
        {"id": leave_id},
    ).first()


def get_approval_state(db: Session, leave_id: int):
    return db.execute(
        text("SELECT id, status, approver_id FROM leave_applications WHERE id = :id LIMIT 1"),
        {"id": leave_id},
    ).fetchone()


def search(
    db: Session,
    *,
    employee_id: Optional[int],
    employee_name: Optional[str],
    status: Optional[int],
    leave_type: Optional[int],
    approver_id: Optional[int],
    limit: int,
    offset: int,
):
    where_clauses = []
    params: dict = {}

    if employee_id is not None:
        where_clauses.append("la.employee_id = :employee_id")
        params["employee_id"] = employee_id
    if employee_name:
        where_clauses.append("la.employee_name LIKE :employee_name")
        params["employee_name"] = f"%{employee_name}%"
    if status is not None:
        where_clauses.append("la.status = :status")
        params["status"] = status
    if leave_type is not None:
        where_clauses.append("la.leave_type = :leave_type")
        params["leave_type"] = leave_type
    if approver_id is not None:
        where_clauses.append("la.approver_id = :approver_id")
        params["approver_id"] = approver_id

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    total = db.execute(
        text(f"SELECT COUNT(*) as total FROM leave_applications la{where_sql}"), params
    ).fetchone().total

    rows = db.execute(
        text(
            f"SELECT {LEAVE_COLUMNS} FROM leave_applications la {where_sql} "
            "ORDER BY la.created_at DESC, la.id DESC LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def list_by_employee(db: Session, employee_id: int):
    return db.execute(
        text(
            f"SELECT {LEAVE_COLUMNS} FROM leave_applications la "
            "WHERE la.employee_id = :employee_id ORDER BY la.created_at DESC, la.id DESC"
        ),
        {"employee_id": employee_id},
    ).fetchall()


def find_overlap(db: Session, employee_id: int, start: date, end: date):
    """查同一员工与该时段重叠的申请（待审批和已批准的都算占用）。"""
    return db.execute(
        text(
            """
            SELECT id, DATE_FORMAT(start_date, '%Y-%m-%d') as start_date,
                   DATE_FORMAT(end_date, '%Y-%m-%d') as end_date
            FROM leave_applications
            WHERE employee_id = :employee_id
              AND status IN (:pending, :approved)
              AND start_date <= :end AND end_date >= :start
            LIMIT 1
            """
        ),
        {
            "employee_id": employee_id,
            "pending": APPROVAL_PENDING,
            "approved": APPROVAL_APPROVED,
            "start": start,
            "end": end,
        },
    ).fetchone()


def insert(
    db: Session,
    *,
    employee_id: int,
    employee_name: str,
    leave_type: int,
    start_date: date,
    end_date: date,
    reason: Optional[str],
    approver_id: int,
    approver_name: str,
) -> int:
    result = db.execute(
        text(
            """
            INSERT INTO leave_applications
                (employee_id, employee_name, leave_type, start_date, end_date, reason,
                 status, approver_id, approver_name)
            VALUES
                (:employee_id, :employee_name, :leave_type, :start_date, :end_date, :reason,
                 :status, :approver_id, :approver_name)
            """
        ),
        {
            "employee_id": employee_id,
            "employee_name": employee_name,
            "leave_type": leave_type,
            "start_date": start_date,
            "end_date": end_date,
            "reason": reason,
            "status": APPROVAL_PENDING,
            "approver_id": approver_id,
            "approver_name": approver_name,
        },
    )
    return result.lastrowid


def approve_pending(
    db: Session, leave_id: int, *, status: int, approver_id: int, approver_name: str
) -> int:
    """写入审批结果，仅对仍处于待审批的申请生效。返回影响行数。"""
    return db.execute(
        text(
            """
            UPDATE leave_applications
            SET status = :status,
                approver_id = :approver_id,
                approver_name = :approver_name,
                approved_at = NOW(),
                updated_at = NOW()
            WHERE id = :id AND status = :pending
            """
        ),
        {
            "status": status,
            "approver_id": approver_id,
            "approver_name": approver_name,
            "id": leave_id,
            "pending": APPROVAL_PENDING,
        },
    ).rowcount


def delete(db: Session, leave_id: int) -> int:
    """返回删除的行数。"""
    return db.execute(
        text("DELETE FROM leave_applications WHERE id = :id"), {"id": leave_id}
    ).rowcount
