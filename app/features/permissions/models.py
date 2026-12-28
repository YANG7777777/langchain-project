from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.sql import func

from app.core.database import Base


class Menu(Base):
    __tablename__ = "menus"

    id = Column(Integer, primary_key=True, index=True)

    menu_name = Column(String(100), nullable=False, index=True)

    menu_code = Column(String(100), nullable=True, unique=True, index=True)

    parent_id = Column(Integer, nullable=True, index=True)

    menu_path = Column(String(255), nullable=True)

    menu_icon = Column(String(100), nullable=True)

    sort_order = Column(Integer, nullable=True, default=0)

    creator_id = Column(Integer, nullable=True)

    updater_id = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class RoleMenu(Base):
    __tablename__ = "role_menus"
    __table_args__ = (UniqueConstraint("role_id", "menu_id", name="uk_role_menus_role_menu"),)

    id = Column(Integer, primary_key=True, index=True)

    role_id = Column(Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)

    menu_id = Column(Integer, ForeignKey("menus.id", ondelete="CASCADE"), nullable=False, index=True)

    creator_id = Column(Integer, nullable=True)

    updater_id = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
