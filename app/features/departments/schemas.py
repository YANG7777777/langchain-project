from typing import Optional

from pydantic import BaseModel, Field


class DepartmentAddRequest(BaseModel):
    dept_name: Optional[str] = Field(None, min_length=1, max_length=100, description="部门名称，不填则使用 dept_code")
    dept_code: Optional[str] = Field(None, max_length=50, description="部门编码")
    parent_dept_code: Optional[str] = Field(None, max_length=50, description="上级部门编码")


class DepartmentUpdateRequest(BaseModel):
    dept_name: Optional[str] = Field(None, min_length=1, max_length=100, description="部门名称")
    dept_code: Optional[str] = Field(None, max_length=50, description="部门编码")
    parent_dept_code: Optional[str] = Field(None, max_length=50, description="上级部门编码")
