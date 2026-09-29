from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.constants import (
    CLOCK_COMPLETED,
    CLOCK_IN_DONE,
    CLOCK_INCOMPLETE,
    CLOCK_STATUS_MAP,
    EMPLOYEE_ACTIVE,
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
)
from app.dependencies.database import get_db
from app.utils.response import fail, fail_internal, ok, page
from app.utils.validators import parse_date_strict, parse_datetime_strict

router = APIRouter(tags=["Clock Records"])


class ClockRecordRequest(BaseModel):
    employee_id: int = Field(..., ge=1, description="员工ID")
    clock_in_time: Optional[str] = Field(None, description="上班打卡时间，YYYY-MM-DD HH:MM:SS")
    clock_out_time: Optional[str] = Field(None, description="下班打卡时间，YYYY-MM-DD HH:MM:SS")
    remark: Optional[str] = Field(None, max_length=500, description="备注")

    @field_validator("clock_in_time", "clock_out_time")
    @classmethod
    def _check_time(cls, v: Optional[str], info) -> Optional[str]:
        parse_datetime_strict(v, info.field_name)
        return v


class ClockRecordUpdateRequest(ClockRecordRequest):
    employee_id: Optional[int] = Field(None, ge=1, description="更新时忽略该字段")


CLOCK_COLUMNS = """
    cr.id, cr.employee_id, cr.employee_name,
    DATE_FORMAT(cr.clock_in_time, '%Y-%m-%d %H:%i:%s') as clock_in_time,
    DATE_FORMAT(cr.clock_out_time, '%Y-%m-%d %H:%i:%s') as clock_out_time,
    DATE_FORMAT(cr.date, '%Y-%m-%d') as date,
    cr.status, cr.remark,
    DATE_FORMAT(cr.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(cr.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def _row_to_record(row) -> dict:
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "employee_name": row.employee_name,
        "clock_in_time": row.clock_in_time,
        "clock_out_time": row.clock_out_time,
        "date": row.date,
        "status": row.status,
        "status_name": CLOCK_STATUS_MAP.get(row.status, "未知"),
        "remark": row.remark,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _require_active_employee(db: Session, employee_id: int):
    """打卡前确认员工存在且在职。原先不校验，库里因此留下了 employee_id=1/29
    这类指向不存在员工的打卡记录。"""
    record = db.execute(
        text("SELECT id, name, status FROM employees WHERE id = :id LIMIT 1"), {"id": employee_id}
    ).fetchone()
    if record is None:
        raise ValueError("员工不存在")
    if record.status != EMPLOYEE_ACTIVE:
        raise ValueError(f"员工「{record.name}」已离职，无法打卡")
    return record


@router.get("/clock-records/all")
async def get_all_clock_records(
    employee_id: Optional[int] = None,
    employee_name: Optional[str] = None,
    status: Optional[int] = Query(None, ge=0, le=2),
    date_start: Optional[str] = Query(None, description="打卡日期起，YYYY-MM-DD"),
    date_end: Optional[str] = Query(None, description="打卡日期止，YYYY-MM-DD"),
    page_: int = Query(1, ge=1, alias="page", description="页码"),
    current: Optional[int] = Query(None, ge=1, description="页码（与 page 等价）"),
    pageSize: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX),
    db: Session = Depends(get_db),
):
    """获取所有打卡记录（分页 + 查询条件）"""
    try:
        current_page = current or page_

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
            params["date_start"] = parse_date_strict(date_start, "date_start")
        if date_end:
            where_clauses.append("cr.date <= :date_end")
            params["date_end"] = parse_date_strict(date_end, "date_end")

        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        total = db.execute(
            text(f"SELECT COUNT(*) as total FROM clock_records cr{where_sql}"), params
        ).fetchone().total

        params["limit"] = pageSize
        params["offset"] = (current_page - 1) * pageSize
        result = db.execute(
            text(
                f"SELECT {CLOCK_COLUMNS} FROM clock_records cr {where_sql} "
                "ORDER BY cr.date DESC, cr.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )

        return page(
            [_row_to_record(r) for r in result], total, current_page, pageSize, "查询打卡记录成功"
        )

    except ValueError as e:
        return fail(str(e))
    except SQLAlchemyError as e:
        return fail_internal(e, "查询打卡记录")
    except Exception as e:
        return fail_internal(e, "查询打卡记录")


@router.get("/clock-records/by-employee/{employee_id}")
async def get_clock_records_by_employee(employee_id: int, db: Session = Depends(get_db)):
    """获取指定员工的打卡记录"""
    try:
        result = db.execute(
            text(
                f"SELECT {CLOCK_COLUMNS} FROM clock_records cr "
                "WHERE cr.employee_id = :employee_id ORDER BY cr.date DESC, cr.id DESC"
            ),
            {"employee_id": employee_id},
        )
        return ok([_row_to_record(r) for r in result], "查询打卡记录成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询打卡记录")
    except Exception as e:
        return fail_internal(e, "查询打卡记录")


@router.get("/clock-records/today/{employee_id}")
async def get_today_clock_record(employee_id: int, db: Session = Depends(get_db)):
    """获取员工今日打卡记录"""
    try:
        row = db.execute(
            text(
                f"SELECT {CLOCK_COLUMNS} FROM clock_records cr "
                "WHERE cr.employee_id = :employee_id AND cr.date = :date LIMIT 1"
            ),
            {"employee_id": employee_id, "date": date.today()},
        ).first()
        return ok(_row_to_record(row) if row else None, "查询今日打卡记录成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询今日打卡记录")
    except Exception as e:
        return fail_internal(e, "查询今日打卡记录")


@router.post("/clock-records/add")
async def add_clock_record(request: ClockRecordRequest, db: Session = Depends(get_db)):
    """补录打卡记录"""
    try:
        employee = _require_active_employee(db, request.employee_id)

        clock_in = parse_datetime_strict(request.clock_in_time, "clock_in_time")
        clock_out = parse_datetime_strict(request.clock_out_time, "clock_out_time")

        if clock_in is None and clock_out is None:
            return fail("上班打卡时间和下班打卡时间至少要填一个")
        if clock_in and clock_out and clock_out < clock_in:
            return fail("下班打卡时间不能早于上班打卡时间")

        # 打卡日期取自打卡时间本身，原先硬取今天，补录昨天的记录会写成今天
        record_date = (clock_in or clock_out).date()
        if clock_in and clock_out and clock_in.date() != clock_out.date():
            return fail("上下班打卡时间必须在同一天")

        if clock_in and clock_out:
            status = CLOCK_COMPLETED
        elif clock_in:
            status = CLOCK_IN_DONE
        else:
            status = CLOCK_INCOMPLETE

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
                "employee_id": request.employee_id,
                "employee_name": employee.name,
                "clock_in_time": clock_in,
                "clock_out_time": clock_out,
                "date": record_date,
                "status": status,
                "remark": request.remark,
            },
        )
        db.commit()
        return ok({"employee_id": request.employee_id, "date": str(record_date)}, "打卡记录已保存")

    except IntegrityError:
        # 依赖 uk_clock_employee_date 唯一约束，替代原先「先查后插」的并发漏洞
        db.rollback()
        return fail("该员工当天已有打卡记录")
    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "保存打卡记录")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "保存打卡记录")


@router.put("/clock-records/update/{record_id}")
async def update_clock_record(
    record_id: int, request: ClockRecordUpdateRequest, db: Session = Depends(get_db)
):
    """更新打卡记录"""
    try:
        existing = db.execute(
            text("SELECT id, clock_in_time, clock_out_time FROM clock_records WHERE id = :id LIMIT 1"),
            {"id": record_id},
        ).fetchone()
        if existing is None:
            return fail("打卡记录不存在")

        updates: dict = {}
        if request.clock_in_time is not None:
            updates["clock_in_time"] = parse_datetime_strict(request.clock_in_time, "clock_in_time")
        if request.clock_out_time is not None:
            updates["clock_out_time"] = parse_datetime_strict(request.clock_out_time, "clock_out_time")
        if request.remark is not None:
            updates["remark"] = request.remark

        if not updates:
            return fail("没有需要更新的字段")

        clock_in = updates.get("clock_in_time", existing.clock_in_time)
        clock_out = updates.get("clock_out_time", existing.clock_out_time)
        if clock_in and clock_out and clock_out < clock_in:
            return fail("下班打卡时间不能早于上班打卡时间")

        # 状态按更新后的实际打卡情况重算，原先只要传了任一时间就无脑写 status = 1
        if clock_in and clock_out:
            updates["status"] = CLOCK_COMPLETED
        elif clock_in:
            updates["status"] = CLOCK_IN_DONE
        else:
            updates["status"] = CLOCK_INCOMPLETE

        set_sql = ", ".join(f"{field} = :{field}" for field in updates)
        db.execute(
            text(f"UPDATE clock_records SET {set_sql}, updated_at = NOW() WHERE id = :id"),
            {**updates, "id": record_id},
        )
        db.commit()
        return ok({"id": record_id}, "更新打卡记录成功")

    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "更新打卡记录")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "更新打卡记录")


@router.delete("/clock-records/delete/{record_id}")
async def delete_clock_record(record_id: int, db: Session = Depends(get_db)):
    """删除打卡记录"""
    try:
        result = db.execute(text("DELETE FROM clock_records WHERE id = :id"), {"id": record_id})
        db.commit()
        if result.rowcount == 0:
            return fail("打卡记录不存在")
        return ok({"id": record_id}, "删除打卡记录成功")
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除打卡记录")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除打卡记录")


@router.post("/clock-records/clock-in")
async def clock_in(employee_id: int = Query(..., ge=1), db: Session = Depends(get_db)):
    """上班打卡"""
    try:
        employee = _require_active_employee(db, employee_id)
        today = date.today()
        # 原先这里写的是 strftime('%Y-%m-%d %H:%i:%s')，%i / %s 是 MySQL 的格式符
        # 而不是 Python 的，实际生成的是形如 "2026-08-21 14:i:1755780000" 的垃圾串。
        # 现在直接把 datetime 交给驱动，不做字符串格式化。
        now = datetime.now()

        existing = db.execute(
            text(
                "SELECT id, clock_in_time FROM clock_records "
                "WHERE employee_id = :employee_id AND date = :date LIMIT 1"
            ),
            {"employee_id": employee_id, "date": today},
        ).first()

        if existing:
            if existing.clock_in_time:
                return fail("今日已上班打卡")
            db.execute(
                text(
                    "UPDATE clock_records SET clock_in_time = :now, status = :status, "
                    "updated_at = NOW() WHERE id = :id"
                ),
                {"now": now, "status": CLOCK_IN_DONE, "id": existing.id},
            )
            db.commit()
            return ok({"clock_in_time": now.strftime("%Y-%m-%d %H:%M:%S")}, "上班打卡成功")

        db.execute(
            text(
                """
                INSERT INTO clock_records
                    (employee_id, employee_name, clock_in_time, date, status)
                VALUES (:employee_id, :employee_name, :now, :date, :status)
                """
            ),
            {
                "employee_id": employee_id,
                "employee_name": employee.name,
                "now": now,
                "date": today,
                "status": CLOCK_IN_DONE,
            },
        )
        db.commit()
        return ok({"clock_in_time": now.strftime("%Y-%m-%d %H:%M:%S")}, "上班打卡成功")

    except IntegrityError:
        db.rollback()
        return fail("今日已打卡")
    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "上班打卡")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "上班打卡")


@router.post("/clock-records/clock-out")
async def clock_out(employee_id: int = Query(..., ge=1), db: Session = Depends(get_db)):
    """下班打卡"""
    try:
        _require_active_employee(db, employee_id)
        today = date.today()
        now = datetime.now()

        existing = db.execute(
            text(
                "SELECT id, clock_in_time, clock_out_time FROM clock_records "
                "WHERE employee_id = :employee_id AND date = :date LIMIT 1"
            ),
            {"employee_id": employee_id, "date": today},
        ).first()

        if not existing:
            return fail("今日未打卡，请先上班打卡")
        if existing.clock_out_time:
            return fail("今日已下班打卡")

        db.execute(
            text(
                "UPDATE clock_records SET clock_out_time = :now, status = :status, "
                "updated_at = NOW() WHERE id = :id"
            ),
            {"now": now, "status": CLOCK_COMPLETED, "id": existing.id},
        )
        db.commit()
        return ok({"clock_out_time": now.strftime("%Y-%m-%d %H:%M:%S")}, "下班打卡成功")

    except ValueError as e:
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "下班打卡")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "下班打卡")
