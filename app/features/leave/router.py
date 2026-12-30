from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.constants import (
    APPROVAL_APPROVED,
    APPROVAL_REJECTED,
    LEAVE_TYPE_MAX,
    LEAVE_TYPE_MIN,
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
    ROLE_SUPER_ADMIN,
)
from app.core.database import get_db
from app.core.auth import is_admin, require_admin, require_employee_access, scoped_employee_id
from app.core.errors import handle_errors
from app.core.response import fail, ok, page
from app.features.leave import service
from app.features.leave.schemas import LeaveApplicationRequest, LeaveApplicationUpdateRequest

router = APIRouter(tags=["Leave"])


@router.get("/leave-applications/all")
@handle_errors("查询请假申请")
def get_all_leave_applications(
    request: Request,
    employee_id: Optional[int] = None,
    employee_name: Optional[str] = None,
    status: Optional[int] = Query(None, ge=0, le=2),
    leave_type: Optional[int] = Query(None, ge=LEAVE_TYPE_MIN, le=LEAVE_TYPE_MAX),
    approver_id: Optional[int] = None,
    page_: int = Query(1, ge=1, alias="page", description="页码"),
    current: Optional[int] = Query(None, ge=1, description="页码（与 page 等价）"),
    pageSize: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX),
    db: Session = Depends(get_db),
):
    """获取所有请假申请（分页 + 查询条件）"""
    if not is_admin(request.state.user):
        employee_id = scoped_employee_id(request.state.user, employee_id)
    current_page = current or page_
    items, total = service.list_applications(
        db,
        employee_id=employee_id,
        employee_name=employee_name,
        status=status,
        leave_type=leave_type,
        approver_id=approver_id,
        page=current_page,
        page_size=pageSize,
    )
    return page(items, total, current_page, pageSize, "查询请假申请成功")


@router.get("/leave-applications/by-employee/{employee_id}")
@handle_errors("查询请假申请")
def get_leave_applications_by_employee(
    employee_id: int, request: Request, db: Session = Depends(get_db)
):
    """获取指定员工的请假申请"""
    require_employee_access(request.state.user, employee_id)
    return ok(service.list_by_employee(db, employee_id), "查询请假申请成功")


@router.post("/leave-applications/add")
@handle_errors("提交请假申请", expose_value_error=True)
def add_leave_application(
    request: LeaveApplicationRequest,
    request_ctx: Request,
    db: Session = Depends(get_db),
):
    """新增请假申请"""
    if not is_admin(request_ctx.state.user):
        require_employee_access(request_ctx.state.user, request.employee_id)
    return ok({"id": service.submit_application(db, request)}, "请假申请提交成功")


# update 与 approve 是同一个审批动作的两个入口，只是入参错误的文案不同，都保留以兼容前端
@router.put("/leave-applications/update/{id}")
@handle_errors("更新请假申请", expose_value_error=True)
def update_leave_application(
    id: int,
    request: LeaveApplicationUpdateRequest,
    current_user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """更新请假申请状态（等价于审批）"""
    if request.status is None:
        return fail("没有需要更新的字段")
    if request.status not in (APPROVAL_APPROVED, APPROVAL_REJECTED):
        return fail("状态只能改为 1（已批准）或 2（已拒绝）")
    message = service.approve_application(
        db,
        id,
        request.status,
        request.approver_id,
        actor_employee_id=current_user.get("employee_id"),
        is_super_admin=current_user.get("role") == ROLE_SUPER_ADMIN,
    )
    return ok({"id": id, "status": request.status}, message)


@router.post("/leave-applications/approve/{id}")
@handle_errors("审批请假申请", expose_value_error=True)
def approve_leave_application(
    id: int,
    request: LeaveApplicationUpdateRequest,
    current_user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """审批请假申请（1-同意，2-不同意）"""
    if request.status not in (APPROVAL_APPROVED, APPROVAL_REJECTED):
        return fail("状态只能是 1（同意）或 2（不同意）")
    message = service.approve_application(
        db,
        id,
        request.status,
        request.approver_id,
        actor_employee_id=current_user.get("employee_id"),
        is_super_admin=current_user.get("role") == ROLE_SUPER_ADMIN,
    )
    return ok({"id": id, "status": request.status}, message)


@router.delete("/leave-applications/delete/{id}")
@handle_errors("删除请假申请")
def delete_leave_application(
    id: int, request: Request, db: Session = Depends(get_db)
):
    """删除请假申请"""
    item = service.get_application(db, id)
    require_employee_access(request.state.user, item["employee_id"])
    service.delete_application(db, id)
    return ok({"id": id}, "删除请假申请成功")


@router.get("/leave-applications/{id}")
@handle_errors("查询请假申请")
def get_leave_application(id: int, request: Request, db: Session = Depends(get_db)):
    """获取单个请假申请

    注意：这条路由必须放在 /leave-applications/all 和 /by-employee/{...} 之后注册，
    否则 "all" 会被当成 {id} 匹配掉。
    """
    item = service.get_application(db, id)
    require_employee_access(request.state.user, item["employee_id"])
    return ok(item, "查询请假申请成功")
