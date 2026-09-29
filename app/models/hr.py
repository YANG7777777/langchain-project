"""员工管理（HR）相关的 ORM 模型。

列定义与 migrations/001_fix_hr_schema.sql 迁移后的真实库保持一致 —— 在这之前，
模型缺 users.role、employees.email/position/approver_id，也没有 Role /
OvertimeRequest，导致换台机器用 init_db.py 建出来的库跑不起来。

注意：接口层目前走的是原生 SQL（sqlalchemy.text），这些模型的作用是「schema 的
唯一声明源」，供 init_db.py 建表和阅读参考，改列时请同时补一条 migrations/ 脚本。
"""

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.sql import func

from app.db.base import Base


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


class LeaveApplication(Base):
    __tablename__ = "leave_applications"

    id = Column(Integer, primary_key=True, index=True)

    employee_id = Column(
        Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )

    employee_name = Column(String(100), nullable=True)

    leave_type = Column(Integer, nullable=False, comment="0-事假 1-病假 2-年假 3-婚假 4-产假 5-其他")

    start_date = Column(DateTime(timezone=True), nullable=False)

    end_date = Column(DateTime(timezone=True), nullable=False)

    reason = Column(String(500), nullable=True)

    status = Column(Integer, nullable=True, default=0, index=True, comment="0-待审批 1-已批准 2-已拒绝")

    approver_id = Column(
        Integer, ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True
    )

    approver_name = Column(String(100), nullable=True)

    approved_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class ClockRecord(Base):
    __tablename__ = "clock_records"
    # 一人一天一条，由数据库保证，替代应用层「先查后插」的 TOCTOU 判断
    __table_args__ = (UniqueConstraint("employee_id", "date", name="uk_clock_employee_date"),)

    id = Column(Integer, primary_key=True, index=True)

    employee_id = Column(
        Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )

    employee_name = Column(String(100), nullable=True)

    clock_in_time = Column(DateTime(timezone=True), nullable=True)

    clock_out_time = Column(DateTime(timezone=True), nullable=True)

    date = Column(Date, nullable=False, index=True, comment="打卡日期")

    status = Column(Integer, nullable=True, default=0, comment="0-未完成 1-已上班打卡 2-已完成")

    remark = Column(String(500), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class OvertimeRequest(Base):
    __tablename__ = "overtime_requests"

    id = Column(Integer, primary_key=True, index=True)

    # 列名沿用 user_id 以保持接口返回体兼容，但它引用的是 employees.id
    user_id = Column(
        Integer,
        ForeignKey("employees.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="申请人，引用 employees.id",
    )

    user_name = Column(String(100), nullable=False)

    overtime_date = Column(Date, nullable=False)

    start_time = Column(Time, nullable=False)

    end_time = Column(Time, nullable=False)

    reason = Column(String(500), nullable=True)

    status = Column(Integer, nullable=True, default=0, comment="0-待审批 1-已批准 2-已拒绝")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
