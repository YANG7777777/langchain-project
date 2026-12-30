"""加班业务逻辑。"""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.constants import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    APPROVAL_REJECTED,
    APPROVAL_STATUS_MAP,
)
from app.core.errors import BusinessError
from app.core.validators import parse_date_strict, parse_time_strict
from app.features.employees.service import require_active_employee
from app.features.overtime import repository as repo
from app.features.overtime.schemas import OvertimeRequestCreate


def _to_dict(row) -> dict:
    return {
        "id": row.id,
        # user_id 保留以兼容旧前端，employee_id 是新的规范字段名
        "user_id": row.user_id,
        "employee_id": row.user_id,
        "user_name": row.user_name,
        "employee_name": row.user_name,
        "overtime_date": row.overtime_date,
        "start_time": str(row.start_time) if row.start_time is not None else None,
        "end_time": str(row.end_time) if row.end_time is not None else None,
        "reason": row.reason,
        "status": row.status,
        "status_name": APPROVAL_STATUS_MAP.get(row.status, "未知"),
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def list_requests(
    db: Session,
    *,
    request_id: Optional[int],
    employee_id: Optional[int],
    user_name: Optional[str],
    status: Optional[int],
    page: int,
    page_size: int,
) -> Tuple[List[dict], int]:
    rows, total = repo.search(
        db,
        request_id=request_id,
        employee_id=employee_id,
        user_name=user_name,
        status=status,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return [_to_dict(r) for r in rows], total


def get_request(db: Session, request_id: int) -> dict:
    row = repo.get_detail(db, request_id)
    if row is None:
        raise BusinessError("加班申请不存在")
    return _to_dict(row)


def submit_request(db: Session, request: OvertimeRequestCreate) -> int:
    employee_id = request.resolved_employee_id()

    # 原先 user_id / user_name 完全由客户端提供且不校验，姓名可以和 ID 对不上，
    # 也可以给不存在的人提加班。现在姓名一律从库里取。
    employee = require_active_employee(db, employee_id, "，无法提交加班申请")

    overtime_date = parse_date_strict(request.overtime_date, "overtime_date")
    if repo.has_active_on_date(db, employee_id, overtime_date):
        raise BusinessError(f"{request.overtime_date} 已有加班申请")

    request_id = repo.insert(
        db,
        employee_id=employee_id,
        employee_name=employee.name,
        overtime_date=overtime_date,
        start_time=parse_time_strict(request.start_time, "start_time"),
        end_time=parse_time_strict(request.end_time, "end_time"),
        reason=request.reason,
    )
    db.commit()
    return request_id


def approve_request(db: Session, request_id: int, status: Optional[int]) -> str:
    """审批。仅允许待审批 → 已批准/已拒绝，避免重复审批和状态回退。返回提示文案。"""
    if status is None:
        raise BusinessError("没有需要更新的字段")
    if status not in (APPROVAL_APPROVED, APPROVAL_REJECTED):
        raise BusinessError("状态只能改为 1（已批准）或 2（已拒绝）")

    existing = repo.get_status(db, request_id)
    if existing is None:
        raise BusinessError("加班申请不存在")
    if existing.status != APPROVAL_PENDING:
        raise BusinessError(
            f"该申请已{APPROVAL_STATUS_MAP.get(existing.status, '处理')}，不能重复审批"
        )

    affected = repo.approve_pending(db, request_id, status)
    if affected == 0:
        raise BusinessError("加班申请不存在或已被处理")
    db.commit()
    return f"加班申请已{'批准' if status == APPROVAL_APPROVED else '拒绝'}"


def delete_request(db: Session, request_id: int) -> None:
    deleted = repo.delete(db, request_id)
    if deleted == 0:
        raise BusinessError("加班申请不存在")
    db.commit()
