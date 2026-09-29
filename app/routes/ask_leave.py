from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.constants import (
    APPROVAL_APPROVED,
    APPROVAL_PENDING,
    APPROVAL_REJECTED,
    APPROVAL_STATUS_MAP,
    EMPLOYEE_ACTIVE,
    LEAVE_TYPE_MAP,
    LEAVE_TYPE_MAX,
    LEAVE_TYPE_MIN,
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
)
from app.dependencies.database import get_db
from app.utils.response import fail, fail_internal, ok, page
from app.utils.validators import parse_date_strict

router = APIRouter(tags=["Leave"])


class LeaveApplicationRequest(BaseModel):
    employee_id: int = Field(..., ge=1, description="员工ID")
    leave_type: int = Field(
        ...,
        ge=LEAVE_TYPE_MIN,
        le=LEAVE_TYPE_MAX,
        description="请假类型: 0-事假, 1-病假, 2-年假, 3-婚假, 4-产假, 5-其他",
    )
    start_date: str = Field(..., description="开始日期，YYYY-MM-DD")
    end_date: str = Field(..., description="结束日期，YYYY-MM-DD")
    reason: Optional[str] = Field(None, max_length=500, description="请假原因")
    approver_id: int = Field(..., ge=1, description="审批人的员工ID")

    @field_validator("start_date", "end_date")
    @classmethod
    def _check_date(cls, v: str, info) -> str:
        parse_date_strict(v, info.field_name)
        return v

    @model_validator(mode="after")
    def _check_range(self):
        start = parse_date_strict(self.start_date, "start_date")
        end = parse_date_strict(self.end_date, "end_date")
        if start and end and end < start:
            raise ValueError("结束日期不能早于开始日期")
        return self


class LeaveApplicationUpdateRequest(BaseModel):
    status: Optional[int] = Field(
        None, ge=0, le=2, description="状态: 0-待审批, 1-已批准, 2-已拒绝"
    )
    approver_id: Optional[int] = Field(None, ge=1, description="审批人的员工ID")


LEAVE_COLUMNS = """
    la.id, la.employee_id, la.employee_name, la.leave_type,
    DATE_FORMAT(la.start_date, '%Y-%m-%d') as start_date,
    DATE_FORMAT(la.end_date, '%Y-%m-%d') as end_date,
    la.reason, la.status, la.approver_id, la.approver_name,
    DATE_FORMAT(la.approved_at, '%Y-%m-%d %H:%i:%s') as approved_at,
    DATE_FORMAT(la.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(la.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def _row_to_leave(row) -> dict:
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


def _require_employee(db: Session, employee_id: int, label: str, must_be_active: bool = False):
    record = db.execute(
        text("SELECT id, name, status FROM employees WHERE id = :id LIMIT 1"), {"id": employee_id}
    ).fetchone()
    if record is None:
        raise ValueError(f"{label}不存在")
    if must_be_active and record.status != EMPLOYEE_ACTIVE:
        raise ValueError(f"{label}「{record.name}」已离职")
    return record


@router.get("/leave-applications/all")
async def get_all_leave_applications(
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
    try:
        current_page = current or page_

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

        params["limit"] = pageSize
        params["offset"] = (current_page - 1) * pageSize
        result = db.execute(
            text(
                f"SELECT {LEAVE_COLUMNS} FROM leave_applications la {where_sql} "
                "ORDER BY la.created_at DESC, la.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )

        return page(
            [_row_to_leave(r) for r in result], total, current_page, pageSize, "查询请假申请成功"
        )

    except SQLAlchemyError as e:
        return fail_internal(e, "查询请假申请")
    except Exception as e:
        return fail_internal(e, "查询请假申请")


@router.get("/leave-applications/by-employee/{employee_id}")
async def get_leave_applications_by_employee(employee_id: int, db: Session = Depends(get_db)):
    """获取指定员工的请假申请"""
    try:
        result = db.execute(
            text(
                f"SELECT {LEAVE_COLUMNS} FROM leave_applications la "
                "WHERE la.employee_id = :employee_id ORDER BY la.created_at DESC, la.id DESC"
            ),
            {"employee_id": employee_id},
        )
        return ok([_row_to_leave(r) for r in result], "查询请假申请成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询请假申请")
    except Exception as e:
        return fail_internal(e, "查询请假申请")


@router.post("/leave-applications/add")
async def add_leave_application(request: LeaveApplicationRequest, db: Session = Depends(get_db)):
    """新增请假申请"""
    try:
        employee = _require_employee(db, request.employee_id, "员工", must_be_active=True)
        approver = _require_employee(db, request.approver_id, "审批人")

        if request.approver_id == request.employee_id:
            return fail("审批人不能是申请人本人")

        start = parse_date_strict(request.start_date, "start_date")
        end = parse_date_strict(request.end_date, "end_date")

        # 同一员工同一时段不允许重复请假（待审批和已批准的都算占用）
        overlap = db.execute(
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
                "employee_id": request.employee_id,
                "pending": APPROVAL_PENDING,
                "approved": APPROVAL_APPROVED,
                "start": start,
                "end": end,
            },
        ).fetchone()
        if overlap:
            return fail(
                f"该时段与已有请假申请重叠（{overlap.start_date} ~ {overlap.end_date}）"
            )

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
                "employee_id": request.employee_id,
                "employee_name": employee.name,
                "leave_type": request.leave_type,
                "start_date": start,
                "end_date": end,
                "reason": request.reason,
                "status": APPROVAL_PENDING,
                "approver_id": request.approver_id,
                "approver_name": approver.name,
            },
        )
        db.commit()
        return ok({"id": result.lastrowid}, "请假申请提交成功")

    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "提交请假申请")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "提交请假申请")


def _apply_approval(
    db: Session, leave_id: int, status: int, approver_id: Optional[int]
) -> dict:
    """审批落库。仅允许待审批 → 已批准/已拒绝，避免重复审批和状态回退。"""
    existing = db.execute(
        text("SELECT id, status, approver_id FROM leave_applications WHERE id = :id LIMIT 1"),
        {"id": leave_id},
    ).fetchone()
    if existing is None:
        return fail("请假申请不存在")

    if existing.status != APPROVAL_PENDING:
        return fail(f"该申请已{APPROVAL_STATUS_MAP.get(existing.status, '处理')}，不能重复审批")

    # 已指定审批人时，不允许被其他人冒名审批或改绑审批人
    if existing.approver_id is not None:
        if approver_id is not None and approver_id != existing.approver_id:
            return fail("只能由申请时指定的审批人处理该申请")
        final_approver_id = existing.approver_id
    else:
        final_approver_id = approver_id
        if not final_approver_id:
            return fail("缺少审批人")

    approver = _require_employee(db, final_approver_id, "审批人")

    result = db.execute(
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
            "approver_id": final_approver_id,
            "approver_name": approver.name,
            "id": leave_id,
            "pending": APPROVAL_PENDING,
        },
    )
    db.commit()

    if result.rowcount == 0:
        return fail("请假申请不存在或已被处理")

    action = "批准" if status == APPROVAL_APPROVED else "拒绝"
    return ok({"id": leave_id, "status": status}, f"请假申请已{action}")


@router.put("/leave-applications/update/{id}")
async def update_leave_application(
    id: int, request: LeaveApplicationUpdateRequest, db: Session = Depends(get_db)
):
    """更新请假申请状态（等价于审批）"""
    try:
        if request.status is None:
            return fail("没有需要更新的字段")
        if request.status not in (APPROVAL_APPROVED, APPROVAL_REJECTED):
            return fail("状态只能改为 1（已批准）或 2（已拒绝）")
        return _apply_approval(db, id, request.status, request.approver_id)
    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "更新请假申请")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "更新请假申请")


@router.post("/leave-applications/approve/{id}")
async def approve_leave_application(
    id: int, request: LeaveApplicationUpdateRequest, db: Session = Depends(get_db)
):
    """审批请假申请（1-同意，2-不同意）"""
    try:
        if request.status not in (APPROVAL_APPROVED, APPROVAL_REJECTED):
            return fail("状态只能是 1（同意）或 2（不同意）")
        return _apply_approval(db, id, request.status, request.approver_id)
    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "审批请假申请")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "审批请假申请")


@router.delete("/leave-applications/delete/{id}")
async def delete_leave_application(id: int, db: Session = Depends(get_db)):
    """删除请假申请"""
    try:
        result = db.execute(text("DELETE FROM leave_applications WHERE id = :id"), {"id": id})
        db.commit()
        if result.rowcount == 0:
            return fail("请假申请不存在")
        return ok({"id": id}, "删除请假申请成功")
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除请假申请")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除请假申请")


@router.get("/leave-applications/{id}")
async def get_leave_application(id: int, db: Session = Depends(get_db)):
    """获取单个请假申请

    注意：这条路由必须放在 /leave-applications/all 和 /by-employee/{...} 之后注册，
    否则 "all" 会被当成 {id} 匹配掉。
    """
    try:
        row = db.execute(
            text(f"SELECT {LEAVE_COLUMNS} FROM leave_applications la WHERE la.id = :id"), {"id": id}
        ).first()
        if row is None:
            return fail("请假申请不存在")
        return ok(_row_to_leave(row), "查询请假申请成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询请假申请")
    except Exception as e:
        return fail_internal(e, "查询请假申请")
