from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.constants import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from app.core.database import get_db
from app.core.auth import is_admin, require_admin, require_employee_access, scoped_employee_id
from app.core.errors import handle_errors
from app.core.response import ok, page
from app.features.overtime import service
from app.features.overtime.schemas import OvertimeRequestCreate, OvertimeRequestUpdate

router = APIRouter(tags=["Overtime Requests"])


@router.get("/overtime-requests/all")
@handle_errors("查询加班申请")
def get_all_overtime_requests(
    request: Request,
    id: Optional[int] = None,
    employee_id: Optional[int] = None,
    user_name: Optional[str] = None,
    status: Optional[int] = Query(None, ge=0, le=2),
    page_: int = Query(1, ge=1, alias="page", description="页码"),
    current: Optional[int] = Query(None, ge=1, description="页码（与 page 等价）"),
    pageSize: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX),
    db: Session = Depends(get_db),
):
    """获取所有加班申请（分页 + 查询条件）"""
    if not is_admin(request.state.user):
        employee_id = scoped_employee_id(request.state.user, employee_id)
    current_page = current or page_
    items, total = service.list_requests(
        db,
        request_id=id,
        employee_id=employee_id,
        user_name=user_name,
        status=status,
        page=current_page,
        page_size=pageSize,
    )
    return page(items, total, current_page, pageSize, "查询加班申请成功")


@router.post("/overtime-requests/add")
@handle_errors("提交加班申请", expose_value_error=True)
def add_overtime_request(
    request: OvertimeRequestCreate,
    request_ctx: Request,
    db: Session = Depends(get_db),
):
    """新增加班申请"""
    if not is_admin(request_ctx.state.user):
        require_employee_access(request_ctx.state.user, request.resolved_employee_id())
    return ok({"id": service.submit_request(db, request)}, "加班申请提交成功")


@router.put("/overtime-requests/update/{id}")
@handle_errors("审批加班申请")
def update_overtime_request(
    id: int,
    request: OvertimeRequestUpdate,
    _: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """审批加班申请（1-同意，2-不同意）"""
    message = service.approve_request(db, id, request.status)
    return ok({"id": id, "status": request.status}, message)


@router.delete("/overtime-requests/delete/{id}")
@handle_errors("删除加班申请")
def delete_overtime_request(id: int, request: Request, db: Session = Depends(get_db)):
    """删除加班申请"""
    item = service.get_request(db, id)
    require_employee_access(request.state.user, item["employee_id"])
    service.delete_request(db, id)
    return ok({"id": id}, "删除加班申请成功")


@router.get("/overtime-requests/{id}")
@handle_errors("查询加班申请")
def get_overtime_request(id: int, request: Request, db: Session = Depends(get_db)):
    """获取单个加班申请

    注意：这条路由必须放在 /overtime-requests/all 之后注册，否则 "all" 会被
    当成 {id} 匹配掉。
    """
    item = service.get_request(db, id)
    require_employee_access(request.state.user, item["employee_id"])
    return ok(item, "查询加班申请成功")
