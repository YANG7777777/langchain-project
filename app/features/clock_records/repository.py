"""clock_records 表的数据访问。只执行 SQL，不提交事务。"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

CLOCK_COLUMNS = """
    cr.id, cr.employee_id, cr.employee_name,
    DATE_FORMAT(cr.clock_in_time, '%Y-%m-%d %H:%i:%s') as clock_in_time,
    DATE_FORMAT(cr.clock_out_time, '%Y-%m-%d %H:%i:%s') as clock_out_time,
    DATE_FORMAT(cr.date, '%Y-%m-%d') as date,
    cr.status, cr.remark,
    DATE_FORMAT(cr.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(cr.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def search(
    db: Session,
    *,
    employee_id: Optional[int],
    employee_name: Optional[str],
    status: Optional[int],
    date_start: Optional[date],
    date_end: Optional[date],
    limit: int,
    offset: int,
):
    where_clauses = []
    params: dict = {}

    if employee_id is not None:
        where_clauses.append("cr.employee_id = :employee_id")
        params["employee_id"] = employee_id
    if employee_name:
        where_clauses.append("cr.employee_name LIKE :employee_name")
        params["employee_name"] = f"%{employee_name}%"
    if status is not None:
        where_clauses.append("cr.status = :status")
        params["status"] = status
    if date_start:
        where_clauses.append("cr.date >= :date_start")
        params["date_start"] = date_start
    if date_end:
        where_clauses.append("cr.date <= :date_end")
        params["date_end"] = date_end

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    total = db.execute(
        text(f"SELECT COUNT(*) as total FROM clock_records cr{where_sql}"), params
    ).fetchone().total

    rows = db.execute(
        text(
            f"SELECT {CLOCK_COLUMNS} FROM clock_records cr {where_sql} "
            "ORDER BY cr.date DESC, cr.id DESC LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def list_by_employee(db: Session, employee_id: int):
    return db.execute(
        text(
            f"SELECT {CLOCK_COLUMNS} FROM clock_records cr "
            "WHERE cr.employee_id = :employee_id ORDER BY cr.date DESC, cr.id DESC"
        ),
        {"employee_id": employee_id},
    ).fetchall()


def get_detail_by_date(db: Session, employee_id: int, day: date):
    """格式化后的打卡记录，用于接口返回。"""
    return db.execute(
        text(
            f"SELECT {CLOCK_COLUMNS} FROM clock_records cr "
            "WHERE cr.employee_id = :employee_id AND cr.date = :date LIMIT 1"
        ),
        {"employee_id": employee_id, "date": day},
    ).first()


def get_times(db: Session, record_id: int):
    """原始 datetime 类型的上下班时间，用于业务判断。"""
    return db.execute(
        text("SELECT id, clock_in_time, clock_out_time FROM clock_records WHERE id = :id LIMIT 1"),
        {"id": record_id},
    ).fetchone()


def get_times_by_date(db: Session, employee_id: int, day: date):
    return db.execute(
        text(
            "SELECT id, clock_in_time, clock_out_time FROM clock_records "
            "WHERE employee_id = :employee_id AND date = :date LIMIT 1"
        ),
        {"employee_id": employee_id, "date": day},
    ).first()


def insert(
    db: Session,
    *,
    employee_id: int,
    employee_name: str,
    clock_in_time: Optional[datetime],
    clock_out_time: Optional[datetime],
    day: date,
    status: int,
    remark: Optional[str],
) -> None:
    db.execute(
        text(
            """
            INSERT INTO clock_records
                (employee_id, employee_name, clock_in_time, clock_out_time, date, status, remark)
            VALUES
                (:employee_id, :employee_name, :clock_in_time, :clock_out_time, :date, :status, :remark)
            """
        ),
        {
            "employee_id": employee_id,
            "employee_name": employee_name,
            "clock_in_time": clock_in_time,
            "clock_out_time": clock_out_time,
            "date": day,
            "status": status,
            "remark": remark,
        },
    )


def update(db: Session, record_id: int, updates: dict) -> None:
    set_sql = ", ".join(f"{field} = :{field}" for field in updates)
    db.execute(
        text(f"UPDATE clock_records SET {set_sql}, updated_at = NOW() WHERE id = :id"),
        {**updates, "id": record_id},
    )


def delete(db: Session, record_id: int) -> int:
    """返回删除的行数。"""
    return db.execute(text("DELETE FROM clock_records WHERE id = :id"), {"id": record_id}).rowcount
