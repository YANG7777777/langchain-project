from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import handle_errors
from app.core.response import ok
from app.features.departments import service
from app.features.departments.schemas import DepartmentAddRequest, DepartmentUpdateRequest

router = APIRouter(tags=["Departments"])


@router.get("/departments/all")
@handle_errors("查询部门列表")
async def departments_all(
    id: Optional[int] = None,
    dept_name: Optional[str] = None,
    db: Session = Depends(get_db),
):
    departments = service.list_departments(db, dept_id=id, dept_name=dept_name)
    return ok({"list": departments, "total": len(departments)}, "查询部门列表成功")


@router.get("/departments/detail/{id}")
@handle_errors("查询部门详情")
async def departments_detail(id: int, db: Session = Depends(get_db)):
    return ok(service.get_department(db, id), "查询部门详情成功")


@router.post("/departments/add")
@handle_errors("新增部门", expose_value_error=True)
async def departments_add(
    request: DepartmentAddRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    return ok(service.create_department(db, request, creator_id), "新增部门成功")


@router.put("/departments/update/{id}")
@handle_errors("修改部门", expose_value_error=True)
async def departments_update(
    id: int,
    request: DepartmentUpdateRequest,
    updater_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    return ok(service.update_department(db, id, request, updater_id), "修改部门成功")


@router.delete("/departments/delete/{id}")
@handle_errors("删除部门")
async def departments_delete(id: int, db: Session = Depends(get_db)):
    service.delete_department(db, id)
    return ok({"id": id}, "删除部门成功")
