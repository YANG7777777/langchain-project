"""blogs 表的数据访问。只执行 SQL，不提交事务。

该表是历史遗留表，没有对应的 ORM 模型，也不归 Alembic / init_db.py 管理。
"""

from sqlalchemy import text
from sqlalchemy.orm import Session


def get(db: Session, blog_id: int):
    return db.execute(
        text("SELECT id, title, content FROM blogs WHERE id = :id LIMIT 1"), {"id": blog_id}
    ).fetchone()


def list_all(db: Session):
    return db.execute(text("SELECT id, title, content FROM blogs")).fetchall()


def insert(db: Session, *, title: str, content: str, author: str) -> int:
    result = db.execute(
        text("INSERT INTO blogs (title, content, author) VALUES (:title, :content, :author)"),
        {"title": title, "content": content, "author": author},
    )
    return result.lastrowid


def update(db: Session, blog_id: int, *, title: str, content: str) -> int:
    """返回影响行数。"""
    return db.execute(
        text("UPDATE blogs SET title = :title, content = :content WHERE id = :id"),
        {"title": title, "content": content, "id": blog_id},
    ).rowcount


def delete(db: Session, blog_id: int) -> int:
    """返回删除的行数。"""
    return db.execute(text("DELETE FROM blogs WHERE id = :id"), {"id": blog_id}).rowcount
