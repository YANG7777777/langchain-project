from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base


class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, index=True)

    # 员工与账号的唯一关联键。此前接口里一会儿按 email 关联、一会儿按 id 关联，
    # 新增时还强行让 users.id = employees.id，两张表的自增序列迟早撞车。
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
        comment="关联的登录账号 users.id",
    )

    name = Column(String(100), nullable=False, index=True)

    gender = Column(String(10), nullable=True)

    birthday = Column(DateTime(timezone=True), nullable=True)

    phone = Column(String(20), nullable=True, index=True)

    email = Column(String(100), nullable=False, unique=True, comment="邮箱，与 users.email 一致")

    # 删部门时用 RESTRICT：部门下还有员工就不许删，避免静默清空员工的部门归属
    dept_code = Column(
        String(50),
        ForeignKey("departments.dept_code", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    department_name = Column(String(100), nullable=True, comment="冗余的部门名，随 dept_code 同步")

    position = Column(String(100), nullable=True)

    hire_date = Column(DateTime(timezone=True), nullable=True)

    confirmation_date = Column(DateTime(timezone=True), nullable=True)

    resignation_date = Column(DateTime(timezone=True), nullable=True)

    status = Column(Integer, nullable=False, default=1, index=True, comment="在职状态: 0-离职, 1-在职")

    salary = Column(Integer, nullable=True)

    education = Column(String(50), nullable=True)

    approver_id = Column(
        Integer,
        ForeignKey("employees.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="上级领导人",
    )

    creator_id = Column(Integer, nullable=True)

    updater_id = Column(Integer, nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
