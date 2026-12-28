"""博客业务逻辑。"""

from typing import List

from sqlalchemy.orm import Session

from app.core.errors import BusinessError
from app.features.blogs import repository as repo

DEFAULT_AUTHOR = "admin"


def _to_dict(record) -> dict:
    return {"id": record.id, "title": record.title, "content": record.content}


def get_blog(db: Session, blog_id: int) -> dict:
    record = repo.get(db, blog_id)
    if record is None:
        raise BusinessError("博客不存在")
    return _to_dict(record)


def list_blogs(db: Session) -> List[dict]:
    return [_to_dict(r) for r in repo.list_all(db)]


def create_blog(db: Session, title: str, content: str) -> int:
    blog_id = repo.insert(db, title=title, content=content, author=DEFAULT_AUTHOR)
    db.commit()
    return blog_id


def update_blog(db: Session, blog_id: int, title: str, content: str) -> None:
    if repo.update(db, blog_id, title=title, content=content) == 0:
        raise BusinessError("博客不存在")
    db.commit()


def delete_blog(db: Session, blog_id: int) -> None:
    if repo.delete(db, blog_id) == 0:
        raise BusinessError("博客不存在")
    db.commit()
