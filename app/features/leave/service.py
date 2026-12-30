"""请假业务逻辑。"""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.constants import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    APPROVAL_STATUS_MAP,
    LEAVE_TYPE_MAP,
)
from app.core.errors import BusinessError
from app.core.validators import parse_date_strict
from app.features.employees.service import require_active_employee, require_employee
from app.features.leave import repository as repo
from app.features.leave.schemas import LeaveApplicationRequest


def _to_dict(row) -> dict:
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "employee_name": row.employee_name,
        "leave_type": row.leave_type,
        "leave_type_name": LEAVE_TYPE_MAP.get(row.leave_type, "未知"),
        "start_date": row.start_date,
        "end_date": row.end_date,
        "reason": row.reason,
        "status": row.status,
        "status_name": APPROVAL_STATUS_MAP.get(row.status, "未知"),
        "approver_id": row.approver_id,
        "approver_name": row.approver_name,
        "approved_at": row.approved_at,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def list_applications(
    db: Session,
    *,
    employee_id: Optional[int],
    employee_name: Optional[str],
    status: Optional[int],
    leave_type: Optional[int],
    approver_id: Optional[int],
    page: int,
    page_size: int,
) -> Tuple[List[dict], int]:
    rows, total = repo.search(
        db,
        employee_id=employee_id,
        employee_name=employee_name,
        status=status,
        leave_type=leave_type,
        approver_id=approver_id,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return [_to_dict(r) for r in rows], total


def list_by_employee(db: Session, employee_id: int) -> List[dict]:
    return [_to_dict(r) for r in repo.list_by_employee(db, employee_id)]


def get_application(db: Session, leave_id: int) -> dict:
    row = repo.get_detail(db, leave_id)
    if row is None:
        raise BusinessError("请假申请不存在")
    return _to_dict(row)


def submit_application(db: Session, request: LeaveApplicationRequest) -> int:
    employee = require_active_employee(db, request.employee_id)
    approver = require_employee(db, request.approver_id, "审批人")

    if request.approver_id == request.employee_id:
        raise BusinessError("审批人不能是申请人本人")

    start = parse_date_strict(request.start_date, "start_date")
    end = parse_date_strict(request.end_date, "end_date")

    overlap = repo.find_overlap(db, request.employee_id, start, end)
    if overlap:
        raise BusinessError(
            f"该时段与已有请假申请重叠（{overlap.start_date} ~ {overlap.end_date}）"
        )

    leave_id = repo.insert(
        db,
        employee_id=request.employee_id,
        employee_name=employee.name,
        leave_type=request.leave_type,
        start_date=start,
        end_date=end,
        reason=request.reason,
        approver_id=request.approver_id,
        approver_name=approver.name,
    )
    db.commit()
    return leave_id


def approve_application(
    db: Session,
    leave_id: int,
    status: int,
    approver_id: Optional[int],
    *,
    actor_employee_id: Optional[int],
    is_super_admin: bool = False,
) -> str:
    """审批。仅允许待审批 → 已批准/已拒绝，避免重复审批和状态回退。返回提示文案。"""
    existing = repo.get_approval_state(db, leave_id)
    if existing is None:
        raise BusinessError("请假申请不存在")
    if existing.status != APPROVAL_PENDING:
        raise BusinessError(
            f"该申请已{APPROVAL_STATUS_MAP.get(existing.status, '处理')}，不能重复审批"
        )

    assigned_approver_id = existing.approver_id or approver_id
    if not assigned_approver_id:
        raise BusinessError("缺少审批人")

    # 普通管理员只能处理指派给自己的申请；超管可兜底处理任意申请。
    if not is_super_admin:
        if actor_employee_id is None or assigned_approver_id != actor_employee_id:
            raise BusinessError("只能审批指派给自己的申请")

    approver = require_employee(db, assigned_approver_id, "审批人")
    affected = repo.approve_pending(
        db,
        leave_id,
        status=status,
        approver_id=assigned_approver_id,
        approver_name=approver.name,
    )
    if affected == 0:
        raise BusinessError("请假申请不存在或已被处理")
    db.commit()

    return f"请假申请已{'批准' if status == APPROVAL_APPROVED else '拒绝'}"


def delete_application(db: Session, leave_id: int) -> None:
    deleted = repo.delete(db, leave_id)
    if deleted == 0:
        raise BusinessError("请假申请不存在")
    db.commit()
