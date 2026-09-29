"""博客接口。对齐统一响应信封，不再把 SQL 异常原文返回前端。"""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.dependencies.database import get_db
from app.schemas.models import BlogsAddRequest, BlogsListResponse, BlogsResponse, BlogsUpdateRequest
from app.utils.response import fail, fail_internal, ok

router = APIRouter(tags=["Blogs"])


@router.get("/blogs/detail/{id}", response_model=BlogsResponse)
async def blogs_check(id: int, db: Session = Depends(get_db)):
    try:
        record = db.execute(
            text("SELECT id, title, content FROM blogs WHERE id = :id LIMIT 1"),
            {"id": id},
        ).fetchone()
        if record is None:
            return fail("博客不存在")
        return ok(
            {"id": record.id, "title": record.title, "content": record.content},
            "查询博客详情成功",
        )
    except SQLAlchemyError as e:
        return fail_internal(e, "查询博客详情")
    except Exception as e:
        return fail_internal(e, "查询博客详情")


@router.get("/blogs/all", response_model=BlogsListResponse)
async def blogs_all(db: Session = Depends(get_db)):
    try:
        records = db.execute(text("SELECT id, title, content FROM blogs")).fetchall()
        blog_list = [
            {"id": record.id, "title": record.title, "content": record.content}
            for record in records
        ]
        return ok(blog_list, "查询博客列表成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询博客列表")
    except Exception as e:
        return fail_internal(e, "查询博客列表")


@router.post("/blogs/add", response_model=BlogsResponse)
async def blogs_add(request: BlogsAddRequest, db: Session = Depends(get_db)):
    try:
        result = db.execute(
            text(
                "INSERT INTO blogs (title, content, author) VALUES (:title, :content, :author)"
            ),
            {"title": request.title, "content": request.content, "author": "admin"},
        )
        db.commit()
        return ok({"id": result.lastrowid, "title": request.title}, "新增博客成功")
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "新增博客")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "新增博客")


@router.put("/blogs/update/{id}", response_model=BlogsResponse)
async def blogs_update(id: int, request: BlogsUpdateRequest, db: Session = Depends(get_db)):
    try:
        result = db.execute(
            text("UPDATE blogs SET title = :title, content = :content WHERE id = :id"),
            {"title": request.title, "content": request.content, "id": id},
        )
        if result.rowcount == 0:
            db.rollback()
            return fail("博客不存在")
        db.commit()
        return ok({"id": id, "title": request.title}, "修改博客成功")
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "修改博客")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "修改博客")


@router.delete("/blogs/delete/{id}", response_model=BlogsResponse)
async def blogs_delete(id: int, db: Session = Depends(get_db)):
    try:
        result = db.execute(text("DELETE FROM blogs WHERE id = :id"), {"id": id})
        if result.rowcount == 0:
            db.rollback()
            return fail("博客不存在")
        db.commit()
        return ok({"id": id}, "删除博客成功")
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除博客")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除博客")
