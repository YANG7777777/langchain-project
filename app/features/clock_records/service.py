"""打卡业务逻辑。"""

from datetime import date, datetime
from typing import List, Optional, Tuple

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.constants import (
    CLOCK_COMPLETED,
    CLOCK_IN_DONE,
    CLOCK_INCOMPLETE,
    CLOCK_STATUS_MAP,
)
from app.core.errors import BusinessError
from app.core.validators import parse_date_strict, parse_datetime_strict
from app.features.clock_records import repository as repo
from app.features.clock_records.schemas import ClockRecordRequest, ClockRecordUpdateRequest
from app.features.employees.service import require_active_employee


def _to_dict(row) -> dict:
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


def _require_clockable(db: Session, employee_id: int):
    """打卡前确认员工存在且在职。原先不校验，库里因此留下了 employee_id=1/29
    这类指向不存在员工的打卡记录。"""
    return require_active_employee(db, employee_id, "，无法打卡")


def _status_of(clock_in: Optional[datetime], clock_out: Optional[datetime]) -> int:
    if clock_in and clock_out:
        return CLOCK_COMPLETED
    if clock_in:
        return CLOCK_IN_DONE
    return CLOCK_INCOMPLETE


def list_records(
    db: Session,
    *,
    employee_id: Optional[int],
    employee_name: Optional[str],
    status: Optional[int],
    date_start: Optional[str],
    date_end: Optional[str],
    page: int,
    page_size: int,
) -> Tuple[List[dict], int]:
    rows, total = repo.search(
        db,
        employee_id=employee_id,
        employee_name=employee_name,
        status=status,
        date_start=parse_date_strict(date_start, "date_start"),
        date_end=parse_date_strict(date_end, "date_end"),
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return [_to_dict(r) for r in rows], total


def list_by_employee(db: Session, employee_id: int) -> List[dict]:
    return [_to_dict(r) for r in repo.list_by_employee(db, employee_id)]


def get_today_record(db: Session, employee_id: int) -> Optional[dict]:
    row = repo.get_detail_by_date(db, employee_id, date.today())
    return _to_dict(row) if row else None


def add_record(db: Session, request: ClockRecordRequest) -> dict:
    """补录打卡。"""
    employee = _require_clockable(db, request.employee_id)

    clock_in = parse_datetime_strict(request.clock_in_time, "clock_in_time")
    clock_out = parse_datetime_strict(request.clock_out_time, "clock_out_time")

    if clock_in is None and clock_out is None:
        raise BusinessError("上班打卡时间和下班打卡时间至少要填一个")
    if clock_in and clock_out and clock_out < clock_in:
        raise BusinessError("下班打卡时间不能早于上班打卡时间")
    if clock_in and clock_out and clock_in.date() != clock_out.date():
        raise BusinessError("上下班打卡时间必须在同一天")

    # 打卡日期取自打卡时间本身，原先硬取今天，补录昨天的记录会写成今天
    record_date = (clock_in or clock_out).date()

    try:
        repo.insert(
            db,
            employee_id=request.employee_id,
            employee_name=employee.name,
            clock_in_time=clock_in,
            clock_out_time=clock_out,
            day=record_date,
            status=_status_of(clock_in, clock_out),
            remark=request.remark,
        )
        db.commit()
    except IntegrityError as exc:
        # 依赖 uk_clock_employee_date 唯一约束，替代原先「先查后插」的并发漏洞
        raise BusinessError("该员工当天已有打卡记录") from exc
    return {"employee_id": request.employee_id, "date": str(record_date)}


def update_record(db: Session, record_id: int, request: ClockRecordUpdateRequest) -> None:
    existing = repo.get_times(db, record_id)
    if existing is None:
        raise BusinessError("打卡记录不存在")

    updates: dict = {}
    if request.clock_in_time is not None:
        updates["clock_in_time"] = parse_datetime_strict(request.clock_in_time, "clock_in_time")
    if request.clock_out_time is not None:
        updates["clock_out_time"] = parse_datetime_strict(request.clock_out_time, "clock_out_time")
    if request.remark is not None:
        updates["remark"] = request.remark

    if not updates:
        raise BusinessError("没有需要更新的字段")

    clock_in = updates.get("clock_in_time", existing.clock_in_time)
    clock_out = updates.get("clock_out_time", existing.clock_out_time)
    if clock_in and clock_out and clock_out < clock_in:
        raise BusinessError("下班打卡时间不能早于上班打卡时间")

    # 状态按更新后的实际打卡情况重算，原先只要传了任一时间就无脑写 status = 1
    updates["status"] = _status_of(clock_in, clock_out)
    repo.update(db, record_id, updates)
    db.commit()


def delete_record(db: Session, record_id: int) -> None:
    deleted = repo.delete(db, record_id)
    db.commit()
    if deleted == 0:
        raise BusinessError("打卡记录不存在")


def clock_in(db: Session, employee_id: int) -> datetime:
    """上班打卡，返回打卡时间。"""
    employee = _require_clockable(db, employee_id)
    today = date.today()
    # 直接把 datetime 交给驱动，不做字符串格式化：原先写的
    # strftime('%Y-%m-%d %H:%i:%s') 用的是 MySQL 格式符，会生成垃圾串
    now = datetime.now()

    existing = repo.get_times_by_date(db, employee_id, today)
    if existing and existing.clock_in_time:
        raise BusinessError("今日已上班打卡")

    try:
        if existing:
            repo.update(db, existing.id, {"clock_in_time": now, "status": CLOCK_IN_DONE})
        else:
            repo.insert(
                db,
                employee_id=employee_id,
                employee_name=employee.name,
                clock_in_time=now,
                clock_out_time=None,
                day=today,
                status=CLOCK_IN_DONE,
                remark=None,
            )
        db.commit()
    except IntegrityError as exc:
        raise BusinessError("今日已打卡") from exc
    return now


def clock_out(db: Session, employee_id: int) -> datetime:
    """下班打卡，返回打卡时间。"""
    _require_clockable(db, employee_id)
    now = datetime.now()

    existing = repo.get_times_by_date(db, employee_id, date.today())
    if not existing:
        raise BusinessError("今日未打卡，请先上班打卡")
    if existing.clock_out_time:
        raise BusinessError("今日已下班打卡")

    repo.update(db, existing.id, {"clock_out_time": now, "status": CLOCK_COMPLETED})
    db.commit()
    return now
