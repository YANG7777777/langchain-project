from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)

    dept_name = Column(String(100), nullable=False, unique=True, index=True)

    dept_code = Column(String(50), nullable=True, unique=True, index=True)

    parent_id = Column(Integer, nullable=True, index=True)

    parent_name = Column(String(100), nullable=True)

    creator_id = Column(Integer, nullable=True)

    updater_id = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
