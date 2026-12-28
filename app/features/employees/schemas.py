"""员工接口的请求模型。

相比最初版本补上了这些校验：
  * gender 原先是任意字符串，'asdf' 也能入库
  * status 原先可为 NULL，员工会处于「既不在职也不离职」的第三态
  * salary 原先可为负数
  * phone 原先无格式校验
  * birthday 原先可以是未来日期
  * resignation_date 原先可以早于 hire_date
  * 日期非法时原先被静默丢弃（见 app/core/validators.py 的说明）

另外用 model_fields_set 区分「没传字段」与「显式传 null」，让 approver_id、
resignation_date 这类字段能被清空 —— 原先所有更新接口都是 `value is not None
才更新`，字段一旦写进去就再也改不回空。
"""

from datetime import date
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.core.constants import (
    EMPLOYEE_ACTIVE,
    GENDER_VALUES,
    ROLE_CODE_MAX,
    ROLE_CODE_MIN,
)
from app.core.validators import parse_date_strict, validate_email, validate_phone

# 可被显式置空的字段（请求里传 null 即清空）
NULLABLE_FIELDS = {
    "gender",
    "birthday",
    "phone",
    "position",
    "confirmation_date",
    "resignation_date",
    "salary",
    "education",
    "approver_id",
    "dept_code",
}

DATE_FIELDS = ("birthday", "hire_date", "confirmation_date", "resignation_date")

# 列表接口允许的排序字段
SORTABLE_FIELDS = ("id", "name", "hire_date", "salary", "status", "created_at")


class _EmployeeBase(BaseModel):
    gender: Optional[str] = Field(None, description=f"性别: {'/'.join(GENDER_VALUES)}")
    birthday: Optional[str] = Field(None, description="生日，格式: YYYY-MM-DD")
    phone: Optional[str] = Field(None, max_length=20, description="手机号")
    email: Optional[str] = Field(None, max_length=100, description="邮箱")
    dept_code: Optional[str] = Field(None, max_length=50, description="部门编码")
    position: Optional[str] = Field(None, max_length=100, description="职位")
    hire_date: Optional[str] = Field(None, description="入职日期，格式: YYYY-MM-DD")
    confirmation_date: Optional[str] = Field(None, description="转正日期，格式: YYYY-MM-DD")
    resignation_date: Optional[str] = Field(None, description="离职日期，格式: YYYY-MM-DD")
    salary: Optional[int] = Field(None, ge=0, le=100_000_000, description="薪资")
    education: Optional[str] = Field(None, max_length=50, description="学历")
    approver_id: Optional[int] = Field(None, ge=1, description="上级领导人的员工ID")

    @field_validator("gender")
    @classmethod
    def _check_gender(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        if v not in GENDER_VALUES:
            raise ValueError(f"性别只能是 {'/'.join(GENDER_VALUES)} 之一")
        return v

    @field_validator("phone")
    @classmethod
    def _check_phone(cls, v: Optional[str]) -> Optional[str]:
        return validate_phone(v)

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: Optional[str]) -> Optional[str]:
        return validate_email(v)

    @field_validator(*DATE_FIELDS)
    @classmethod
    def _check_date_format(cls, v: Optional[str], info) -> Optional[str]:
        # 只校验格式，抛出的 ValueError 由 FastAPI 转成 422
        parse_date_strict(v, info.field_name)
        return v

    @model_validator(mode="after")
    def _check_date_order(self):
        parsed = {f: parse_date_strict(getattr(self, f, None), f) for f in DATE_FIELDS}

        if parsed["birthday"] and parsed["birthday"] > date.today():
            raise ValueError("生日不能是未来日期")

        hire, confirm, resign = parsed["hire_date"], parsed["confirmation_date"], parsed["resignation_date"]
        if hire and confirm and confirm < hire:
            raise ValueError("转正日期不能早于入职日期")
        if hire and resign and resign < hire:
            raise ValueError("离职日期不能早于入职日期")
        if parsed["birthday"] and hire and hire < parsed["birthday"]:
            raise ValueError("入职日期不能早于生日")
        return self

    def changed_fields(self) -> dict[str, Any]:
        """只返回请求里显式出现过的字段，从而区分「没传」和「传了 null」。"""
        return {name: getattr(self, name) for name in self.model_fields_set}


class EmployeeAddRequest(_EmployeeBase):
    name: str = Field(..., min_length=1, max_length=100, description="姓名")
    # email 改必填：员工新增会同时开登录账号，而 users.email 是 NOT NULL UNIQUE，
    # 原先 email 可空导致「员工已入库、账号创建失败」的半条数据
    email: str = Field(..., max_length=100, description="邮箱，同时作为登录账号的邮箱")
    status: int = Field(EMPLOYEE_ACTIVE, ge=0, le=1, description="在职状态: 0-离职, 1-在职")
    role_code: Optional[int] = Field(
        None, ge=ROLE_CODE_MIN, le=ROLE_CODE_MAX, description="角色: 0-超管, 1-管理员, 2-员工"
    )
    role: Optional[int] = Field(
        None, ge=ROLE_CODE_MIN, le=ROLE_CODE_MAX, description="【已废弃】等价于 role_code"
    )

    @field_validator("email")
    @classmethod
    def _require_email(cls, v: str) -> str:
        parsed = validate_email(v)
        if not parsed:
            raise ValueError("邮箱不能为空")
        return parsed

    def resolved_role_code(self) -> Optional[int]:
        """role_code 优先，role 作为旧前端的兼容别名。"""
        return self.role_code if self.role_code is not None else self.role


class EmployeeUpdateRequest(_EmployeeBase):
    name: Optional[str] = Field(None, min_length=1, max_length=100, description="姓名")
    status: Optional[int] = Field(None, ge=0, le=1, description="在职状态: 0-离职, 1-在职")
    role_code: Optional[int] = Field(
        None, ge=ROLE_CODE_MIN, le=ROLE_CODE_MAX, description="角色: 0-超管, 1-管理员, 2-员工"
    )
    role_id: Optional[int] = Field(
        None, ge=1, description="【已废弃】roles.id，会被换算成 role_code"
    )
