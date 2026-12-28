from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import handle_errors
from app.core.response import ok
from app.features.blogs import service
from app.features.blogs.schemas import (
    BlogsAddRequest,
    BlogsListResponse,
    BlogsResponse,
    BlogsUpdateRequest,
)

router = APIRouter(tags=["Blogs"])


@router.get("/blogs/detail/{id}", response_model=BlogsResponse)
@handle_errors("查询博客详情")
async def blogs_check(id: int, db: Session = Depends(get_db)):
    return ok(service.get_blog(db, id), "查询博客详情成功")


@router.get("/blogs/all", response_model=BlogsListResponse)
@handle_errors("查询博客列表")
async def blogs_all(db: Session = Depends(get_db)):
    return ok(service.list_blogs(db), "查询博客列表成功")


@router.post("/blogs/add", response_model=BlogsResponse)
@handle_errors("新增博客")
async def blogs_add(request: BlogsAddRequest, db: Session = Depends(get_db)):
    blog_id = service.create_blog(db, request.title, request.content)
    return ok({"id": blog_id, "title": request.title}, "新增博客成功")


@router.put("/blogs/update/{id}", response_model=BlogsResponse)
@handle_errors("修改博客")
async def blogs_update(id: int, request: BlogsUpdateRequest, db: Session = Depends(get_db)):
    service.update_blog(db, id, request.title, request.content)
    return ok({"id": id, "title": request.title}, "修改博客成功")


@router.delete("/blogs/delete/{id}", response_model=BlogsResponse)
@handle_errors("删除博客")
async def blogs_delete(id: int, db: Session = Depends(get_db)):
    service.delete_blog(db, id)
    return ok({"id": id}, "删除博客成功")
