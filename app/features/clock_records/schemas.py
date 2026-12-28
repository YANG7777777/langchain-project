from typing import Optional

from pydantic import BaseModel, Field, field_validator

from app.core.validators import parse_datetime_strict


class ClockRecordRequest(BaseModel):
    employee_id: int = Field(..., ge=1, description="员工ID")
    clock_in_time: Optional[str] = Field(None, description="上班打卡时间，YYYY-MM-DD HH:MM:SS")
    clock_out_time: Optional[str] = Field(None, description="下班打卡时间，YYYY-MM-DD HH:MM:SS")
    remark: Optional[str] = Field(None, max_length=500, description="备注")

    @field_validator("clock_in_time", "clock_out_time")
    @classmethod
    def _check_time(cls, v: Optional[str], info) -> Optional[str]:
        parse_datetime_strict(v, info.field_name)
        return v


class ClockRecordUpdateRequest(ClockRecordRequest):
    employee_id: Optional[int] = Field(None, ge=1, description="更新时忽略该字段")
