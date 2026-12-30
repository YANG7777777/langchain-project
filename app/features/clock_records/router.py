from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.constants import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from app.core.database import get_db
from app.core.auth import is_admin, require_admin, require_employee_access, scoped_employee_id
from app.core.errors import handle_errors
from app.core.response import ok, page
from app.features.clock_records import service
from app.features.clock_records.schemas import ClockRecordRequest, ClockRecordUpdateRequest

router = APIRouter(tags=["Clock Records"])

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@router.get("/clock-records/all")
@handle_errors("查询打卡记录", expose_value_error=True)
def get_all_clock_records(
    request: Request,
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
    if not is_admin(request.state.user):
        employee_id = scoped_employee_id(request.state.user, employee_id)
    current_page = current or page_
    items, total = service.list_records(
        db,
        employee_id=employee_id,
        employee_name=employee_name,
        status=status,
        date_start=date_start,
        date_end=date_end,
        page=current_page,
        page_size=pageSize,
    )
    return page(items, total, current_page, pageSize, "查询打卡记录成功")


@router.get("/clock-records/by-employee/{employee_id}")
@handle_errors("查询打卡记录")
def get_clock_records_by_employee(
    employee_id: int, request: Request, db: Session = Depends(get_db)
):
    """获取指定员工的打卡记录"""
    require_employee_access(request.state.user, employee_id)
    return ok(service.list_by_employee(db, employee_id), "查询打卡记录成功")


@router.get("/clock-records/today/{employee_id}")
@handle_errors("查询今日打卡记录")
def get_today_clock_record(
    employee_id: int, request: Request, db: Session = Depends(get_db)
):
    """获取员工今日打卡记录"""
    require_employee_access(request.state.user, employee_id)
    return ok(service.get_today_record(db, employee_id), "查询今日打卡记录成功")


@router.post("/clock-records/add")
@handle_errors("保存打卡记录", expose_value_error=True)
def add_clock_record(
    request: ClockRecordRequest,
    _: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """补录打卡记录"""
    return ok(service.add_record(db, request), "打卡记录已保存")


@router.put("/clock-records/update/{record_id}")
@handle_errors("更新打卡记录", expose_value_error=True)
def update_clock_record(
    record_id: int,
    request: ClockRecordUpdateRequest,
    _: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """更新打卡记录"""
    service.update_record(db, record_id, request)
    return ok({"id": record_id}, "更新打卡记录成功")


@router.delete("/clock-records/delete/{record_id}")
@handle_errors("删除打卡记录")
def delete_clock_record(
    record_id: int, _: dict = Depends(require_admin), db: Session = Depends(get_db)
):
    """删除打卡记录"""
    service.delete_record(db, record_id)
    return ok({"id": record_id}, "删除打卡记录成功")


@router.post("/clock-records/clock-in")
@handle_errors("上班打卡", expose_value_error=True)
def clock_in(
    request: Request,
    employee_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
):
    """上班打卡"""
    require_employee_access(request.state.user, employee_id)
    now = service.clock_in(db, employee_id)
    return ok({"clock_in_time": now.strftime(DATETIME_FORMAT)}, "上班打卡成功")


@router.post("/clock-records/clock-out")
@handle_errors("下班打卡", expose_value_error=True)
def clock_out(
    request: Request,
    employee_id: int = Query(..., ge=1),
    db: Session = Depends(get_db),
):
    """下班打卡"""
    require_employee_access(request.state.user, employee_id)
    now = service.clock_out(db, employee_id)
    return ok({"clock_out_time": now.strftime(DATETIME_FORMAT)}, "下班打卡成功")
