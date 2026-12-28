from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base


class User(Base):
    """登录账号。人事信息在 Employee，两者通过 Employee.user_id 关联。"""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    username = Column(String(50), nullable=False, unique=True, index=True)

    password = Column(String(255), nullable=False, comment="bcrypt 哈希")

    email = Column(String(100), nullable=False, unique=True, index=True)

    role = Column(Integer, nullable=False, default=2, comment="角色，对应 roles.role_code")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
