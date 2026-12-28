from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import PAGE_SIZE_DEFAULT, PAGE_SIZE_MAX
from app.core.database import get_db
from app.core.errors import handle_errors
from app.core.response import ok, page
from app.features.users import service
from app.features.users.schemas import UserAddRequest, UserUpdateRequest

router = APIRouter(tags=["Users"])


# 获取用户详情
@router.get("/users/detail/{id}")
@handle_errors("查询用户详情")
async def users_detail(id: int, db: Session = Depends(get_db)):
    return ok(service.get_user(db, id), "查询用户详情成功")


# 获取所有用户（支持按 id / username / employee_name / role 过滤，分页）
@router.get("/users/all")
@handle_errors("查询用户列表")
async def users_all(
    id: Optional[int] = None,
    username: Optional[str] = None,
    employee_name: Optional[str] = Query(None, description="员工姓名（用户名）模糊搜索"),
    role: Optional[int] = Query(None, ge=0),
    page_: int = Query(1, ge=1, alias="page", description="页码"),
    current: Optional[int] = Query(None, ge=1, description="页码（与 page 等价）"),
    pageSize: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX, description="每页条数"),
    db: Session = Depends(get_db),
):
    current_page = current or page_
    items, total = service.list_users(
        db,
        user_id=id,
        username=username,
        employee_name=employee_name,
        role=role,
        page=current_page,
        page_size=pageSize,
    )
    return page(items, total, current_page, pageSize, "查询用户列表成功")


# 新增用户
@router.post("/users/add")
@handle_errors("新增用户")
async def users_add(request: UserAddRequest, db: Session = Depends(get_db)):
    return ok(service.create_user(db, request), "新增用户成功")


# 修改用户
@router.put("/users/update/{id}")
@handle_errors("修改用户")
async def users_update(id: int, request: UserUpdateRequest, db: Session = Depends(get_db)):
    return ok(service.update_user(db, id, request), "修改用户成功")


# 删除用户
@router.delete("/users/delete/{id}")
@handle_errors("删除用户")
async def users_delete(id: int, db: Session = Depends(get_db)):
    data, message = service.delete_user(db, id)
    return ok(data, message)
