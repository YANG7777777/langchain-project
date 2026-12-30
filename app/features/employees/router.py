from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.auth import is_admin, require_admin, require_employee_access
from app.core.constants import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from app.core.database import get_db
from app.core.errors import handle_errors
from app.core.response import ok, page
from app.features.employees import service
from app.features.employees.schemas import (
    SORTABLE_FIELDS,
    EmployeeAddRequest,
    EmployeeUpdateRequest,
)

router = APIRouter(tags=["Employees"])


# 获取所有员工（分页 + 按姓名/部门/在职状态/职位/入职日期筛选）
@router.get("/employees/all")
@handle_errors("查询员工列表", expose_value_error=True)
def employees_all(
    request: Request,
    id: Optional[int] = None,
    user_id: Optional[int] = Query(None, ge=1, description="关联账号 ID（users.id）"),
    name: Optional[str] = None,
    dept_code: Optional[str] = None,
    status: Optional[int] = Query(None, ge=0, le=1),
    position: Optional[str] = None,
    hire_date_start: Optional[str] = Query(None, description="入职日期起，YYYY-MM-DD"),
    hire_date_end: Optional[str] = Query(None, description="入职日期止，YYYY-MM-DD"),
    page_: int = Query(1, ge=1, alias="page", description="页码"),
    current: Optional[int] = Query(None, ge=1, description="页码（与 page 等价）"),
    pageSize: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX, description="每页条数"),
    sortBy: str = Query("id", description=f"排序字段: {'/'.join(SORTABLE_FIELDS)}"),
    sortOrder: str = Query("asc", pattern="^(asc|desc|ASC|DESC)$"),
    db: Session = Depends(get_db),
):
    current_user = request.state.user
    if not is_admin(current_user):
        own_employee_id = current_user.get("employee_id")
        if own_employee_id is None:
            return page([], 0, 1, pageSize, "查询员工列表成功")
        employee_id = own_employee_id
        user_id = None
    current_page = current or page_
    items, total = service.list_employees(
        db,
        employee_id=id,
        user_id=user_id,
        name=name,
        dept_code=dept_code,
        status=status,
        position=position,
        hire_date_start=hire_date_start,
        hire_date_end=hire_date_end,
        sort_by=sortBy,
        sort_order=sortOrder,
        page=current_page,
        page_size=pageSize,
    )
    return page(items, total, current_page, pageSize, "查询员工列表成功")


# 获取员工详情
@router.get("/employees/detail/{id}")
@handle_errors("查询员工详情")
def employees_detail(id: int, request: Request, db: Session = Depends(get_db)):
    require_employee_access(request.state.user, id)
    return ok(service.get_employee(db, id), "查询员工详情成功")


# 获取所有管理员（含超管）
@router.get("/employees/admins")
@handle_errors("查询管理员列表")
def get_all_admins(request: Request, db: Session = Depends(get_db)):
    rows = service.list_admins(db)
    if not is_admin(request.state.user):
        rows = [
            {
                "id": row["id"],
                "name": row["name"],
                "role_id": row["role_id"],
                "role_code": row["role_code"],
                "role_name": row["role_name"],
            }
            for row in rows
        ]
    return ok(rows, "查询管理员列表成功")


# 新增员工（同时开通登录账号，整个过程在一个事务里）
@router.post("/employees/add")
@handle_errors("新增员工", expose_value_error=True)
def employees_add(
    request: EmployeeAddRequest,
    current_user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ok(
        service.create_employee(
            db, request, current_user["user_id"], current_user["role"]
        ),
        "新增员工成功，已同时开通登录账号",
    )


# 修改员工
@router.put("/employees/update/{id}")
@handle_errors("修改员工", expose_value_error=True)
def employees_update(
    id: int,
    request: EmployeeUpdateRequest,
    current_user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return ok(
        service.update_employee(
            db,
            id,
            request,
            current_user["user_id"],
            current_user["role"],
            current_user.get("employee_id"),
        ),
        "修改员工成功",
    )


# 删除员工：默认软删除（转为离职），hard=true 才物理删除
@router.delete("/employees/delete/{id}")
@handle_errors("删除员工")
def employees_delete(
    id: int,
    hard: bool = Query(False, description="true 时物理删除，并级联清理打卡/请假/加班记录"),
    current_user: dict = Depends(require_admin),
    db: Session = Depends(get_db),
):
    data, message = service.delete_employee(
        db, id, hard, current_user["role"], current_user.get("employee_id")
    )
    return ok(data, message)
