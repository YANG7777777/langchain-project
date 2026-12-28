from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.constants import LEAVE_TYPE_MAX, LEAVE_TYPE_MIN
from app.core.validators import parse_date_strict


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
