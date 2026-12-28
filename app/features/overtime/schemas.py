from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.validators import parse_date_strict, parse_time_strict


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
