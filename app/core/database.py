"""数据库引擎、会话与 ORM 基类。"""

from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.core.config import DATABASE_ECHO, DATABASE_URL

if not DATABASE_URL:
    raise RuntimeError(
        "未配置 DATABASE_URL。请在 .env 中设置，例如："
        "mysql+pymysql://user:password@localhost:3306/dbname"
    )

engine = create_engine(DATABASE_URL, echo=DATABASE_ECHO)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 所有 ORM 模型的基类
Base = declarative_base()


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：每个请求一个会话，请求结束自动关闭（未提交的改动随之回滚）。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
