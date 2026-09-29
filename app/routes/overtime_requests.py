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
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
)
from app.dependencies.database import get_db
from app.utils.response import fail, fail_internal, ok, page
from app.utils.validators import parse_date_strict, parse_time_strict

router = APIRouter(tags=["Overtime Requests"])


class OvertimeRequestCreate(BaseModel):
    # 表里的列名是 user_id，但它引用的是 employees.id。入参统一叫 employee_id，
    # user_id 作为旧前端的兼容别名保留。
    employee_id: Optional[int] = Field(None, ge=1, description="申请人的员工ID")
    user_id: Optional[int] = Field(None, ge=1, description="【已废弃】等价于 employee_id")
    overtime_date: str = Field(..., description="加班日期，YYYY-MM-DD")
    start_time: str = Field(..., description="开始时间，HH:MM 或 HH:MM:SS")
    end_time: str = Field(..., description="结束时间，HH:MM 或 HH:MM:SS")
    reason: Optional[str] = Field(None, max_length=500, description="加班原因")

    @field_validator("overtime_date")
    @classmethod
    def _check_date(cls, v: str, info) -> str:
        parse_date_strict(v, info.field_name)
        return v

    @field_validator("start_time", "end_time")
    @classmethod
    def _check_time(cls, v: str, info) -> str:
        parse_time_strict(v, info.field_name)
        return v

    @model_validator(mode="after")
    def _check_consistency(self):
        if self.employee_id is None and self.user_id is None:
            raise ValueError("employee_id 不能为空")
        start = parse_time_strict(self.start_time, "start_time")
        end = parse_time_strict(self.end_time, "end_time")
        if start and end and end <= start:
            raise ValueError("结束时间必须晚于开始时间")
        return self

    def resolved_employee_id(self) -> int:
        return self.employee_id if self.employee_id is not None else self.user_id


class OvertimeRequestUpdate(BaseModel):
    status: Optional[int] = Field(
        None, ge=0, le=2, description="状态: 0-待审批, 1-已批准, 2-已拒绝"
    )


OVERTIME_COLUMNS = """
    otr.id, otr.user_id, otr.user_name,
    DATE_FORMAT(otr.overtime_date, '%Y-%m-%d') as overtime_date,
    otr.start_time, otr.end_time, otr.reason, otr.status,
    DATE_FORMAT(otr.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(otr.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def _row_to_overtime(row) -> dict:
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


@router.get("/overtime-requests/all")
async def get_all_overtime_requests(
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
    try:
        current_page = current or page_

        where_clauses = []
        params: dict = {}

        if id is not None:
            where_clauses.append("otr.id = :id")
            params["id"] = id
        if employee_id is not None:
            where_clauses.append("otr.user_id = :employee_id")
            params["employee_id"] = employee_id
        if user_name:
            where_clauses.append("otr.user_name LIKE :user_name")
            params["user_name"] = f"%{user_name}%"
        if status is not None:
            where_clauses.append("otr.status = :status")
            params["status"] = status

        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        total = db.execute(
            text(f"SELECT COUNT(*) as total FROM overtime_requests otr{where_sql}"), params
        ).fetchone().total

        params["limit"] = pageSize
        params["offset"] = (current_page - 1) * pageSize
        result = db.execute(
            text(
                f"SELECT {OVERTIME_COLUMNS} FROM overtime_requests otr {where_sql} "
                "ORDER BY otr.created_at DESC, otr.id DESC LIMIT :limit OFFSET :offset"
            ),
            params,
        )

        return page(
            [_row_to_overtime(r) for r in result], total, current_page, pageSize, "查询加班申请成功"
        )

    except SQLAlchemyError as e:
        return fail_internal(e, "查询加班申请")
    except Exception as e:
        return fail_internal(e, "查询加班申请")


@router.post("/overtime-requests/add")
async def add_overtime_request(request: OvertimeRequestCreate, db: Session = Depends(get_db)):
    """新增加班申请"""
    try:
        employee_id = request.resolved_employee_id()

        # 原先 user_id / user_name 完全由客户端提供且不校验，姓名可以和 ID 对不上，
        # 也可以给不存在的人提加班。现在姓名一律从库里取。
        employee = db.execute(
            text("SELECT id, name, status FROM employees WHERE id = :id LIMIT 1"),
            {"id": employee_id},
        ).fetchone()
        if employee is None:
            return fail("员工不存在")
        if employee.status != EMPLOYEE_ACTIVE:
            return fail(f"员工「{employee.name}」已离职，无法提交加班申请")

        overtime_date = parse_date_strict(request.overtime_date, "overtime_date")

        duplicate = db.execute(
            text(
                "SELECT id FROM overtime_requests WHERE user_id = :employee_id "
                "AND overtime_date = :overtime_date AND status IN (:pending, :approved) LIMIT 1"
            ),
            {
                "employee_id": employee_id,
                "overtime_date": overtime_date,
                "pending": APPROVAL_PENDING,
                "approved": APPROVAL_APPROVED,
            },
        ).fetchone()
        if duplicate:
            return fail(f"{request.overtime_date} 已有加班申请")

        result = db.execute(
            text(
                """
                INSERT INTO overtime_requests
                    (user_id, user_name, overtime_date, start_time, end_time, reason, status,
                     created_at, updated_at)
                VALUES
                    (:user_id, :user_name, :overtime_date, :start_time, :end_time, :reason, :status,
                     NOW(), NOW())
                """
            ),
            {
                "user_id": employee_id,
                "user_name": employee.name,
                "overtime_date": overtime_date,
                "start_time": parse_time_strict(request.start_time, "start_time"),
                "end_time": parse_time_strict(request.end_time, "end_time"),
                "reason": request.reason,
                "status": APPROVAL_PENDING,
            },
        )
        db.commit()
        return ok({"id": result.lastrowid}, "加班申请提交成功")

    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "提交加班申请")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "提交加班申请")


@router.put("/overtime-requests/update/{id}")
async def update_overtime_request(
    id: int, request: OvertimeRequestUpdate, db: Session = Depends(get_db)
):
    """审批加班申请（1-同意，2-不同意）"""
    try:
        if request.status is None:
            return fail("没有需要更新的字段")
        if request.status not in (APPROVAL_APPROVED, APPROVAL_REJECTED):
            return fail("状态只能改为 1（已批准）或 2（已拒绝）")

        existing = db.execute(
            text("SELECT id, status FROM overtime_requests WHERE id = :id LIMIT 1"), {"id": id}
        ).fetchone()
        if existing is None:
            return fail("加班申请不存在")
        # 仅允许待审批 → 已批准/已拒绝，避免重复审批和状态回退
        if existing.status != APPROVAL_PENDING:
            return fail(f"该申请已{APPROVAL_STATUS_MAP.get(existing.status, '处理')}，不能重复审批")

        db.execute(
            text(
                "UPDATE overtime_requests SET status = :status, updated_at = NOW() "
                "WHERE id = :id AND status = :pending"
            ),
            {"status": request.status, "id": id, "pending": APPROVAL_PENDING},
        )
        db.commit()

        action = "批准" if request.status == APPROVAL_APPROVED else "拒绝"
        return ok({"id": id, "status": request.status}, f"加班申请已{action}")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "审批加班申请")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "审批加班申请")


@router.delete("/overtime-requests/delete/{id}")
async def delete_overtime_request(id: int, db: Session = Depends(get_db)):
    """删除加班申请"""
    try:
        result = db.execute(text("DELETE FROM overtime_requests WHERE id = :id"), {"id": id})
        db.commit()
        if result.rowcount == 0:
            return fail("加班申请不存在")
        return ok({"id": id}, "删除加班申请成功")
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除加班申请")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除加班申请")


@router.get("/overtime-requests/{id}")
async def get_overtime_request(id: int, db: Session = Depends(get_db)):
    """获取单个加班申请

    注意：这条路由必须放在 /overtime-requests/all 之后注册，否则 "all" 会被
    当成 {id} 匹配掉。
    """
    try:
        row = db.execute(
            text(f"SELECT {OVERTIME_COLUMNS} FROM overtime_requests otr WHERE otr.id = :id"),
            {"id": id},
        ).first()
        if row is None:
            return fail("加班申请不存在")
        return ok(_row_to_overtime(row), "查询加班申请成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询加班申请")
    except Exception as e:
        return fail_internal(e, "查询加班申请")
