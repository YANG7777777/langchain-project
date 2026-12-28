from sqlalchemy import Column, DateTime, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, index=True)

    role_name = Column(String(50), nullable=False)

    # users.role 关联的是 role_code 而不是 id，所以它必须唯一
    role_code = Column(Integer, nullable=False, unique=True, index=True)

    role_id = Column(Integer, nullable=True, comment="父角色 ID")

    creator_id = Column(Integer, nullable=True)

    updater_id = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
