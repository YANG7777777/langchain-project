"""baseline existing schema

Revision ID: a498f887d288
Revises: 
Create Date: 2026-12-22 10:08:21.878447

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a498f887d288'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing_tables() -> set:
    # 离线模式（--sql）没有数据库连接，按空库输出完整建表语句
    if op.get_context().as_sql:
        return set()
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    """在空库上建出全部表；已存在的表原样跳过。

    这份基线最初是空的，只用来给已有数据库登记版本。现在补上建表语句，新环境
    执行 upgrade head 就能得到完整结构，已有数据库执行时仍然不会被改动。
    """
    existing = _existing_tables()

    if 'conversations' not in existing:
        op.create_table(
            'conversations',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('question', sa.Text(), nullable=False),
            sa.Column('answer', sa.Text(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_conversations_id'), 'conversations', ['id'], unique=False)

    if 'departments' not in existing:
        op.create_table(
            'departments',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('dept_name', sa.String(length=100), nullable=False),
            sa.Column('dept_code', sa.String(length=50), nullable=True),
            sa.Column('parent_id', sa.Integer(), nullable=True),
            sa.Column('parent_name', sa.String(length=100), nullable=True),
            sa.Column('creator_id', sa.Integer(), nullable=True),
            sa.Column('updater_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_departments_dept_code'), 'departments', ['dept_code'], unique=True)
        op.create_index(op.f('ix_departments_dept_name'), 'departments', ['dept_name'], unique=True)
        op.create_index(op.f('ix_departments_id'), 'departments', ['id'], unique=False)
        op.create_index(op.f('ix_departments_parent_id'), 'departments', ['parent_id'], unique=False)

    if 'menus' not in existing:
        op.create_table(
            'menus',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('menu_name', sa.String(length=100), nullable=False),
            sa.Column('menu_code', sa.String(length=100), nullable=True),
            sa.Column('parent_id', sa.Integer(), nullable=True),
            sa.Column('menu_path', sa.String(length=255), nullable=True),
            sa.Column('menu_icon', sa.String(length=100), nullable=True),
            sa.Column('sort_order', sa.Integer(), nullable=True),
            sa.Column('creator_id', sa.Integer(), nullable=True),
            sa.Column('updater_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_menus_id'), 'menus', ['id'], unique=False)
        op.create_index(op.f('ix_menus_menu_code'), 'menus', ['menu_code'], unique=True)
        op.create_index(op.f('ix_menus_menu_name'), 'menus', ['menu_name'], unique=False)
        op.create_index(op.f('ix_menus_parent_id'), 'menus', ['parent_id'], unique=False)

    if 'roles' not in existing:
        op.create_table(
            'roles',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('role_name', sa.String(length=50), nullable=False),
            sa.Column('role_code', sa.Integer(), nullable=False),
            sa.Column('role_id', sa.Integer(), nullable=True, comment='父角色 ID'),
            sa.Column('creator_id', sa.Integer(), nullable=True),
            sa.Column('updater_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_roles_id'), 'roles', ['id'], unique=False)
        op.create_index(op.f('ix_roles_role_code'), 'roles', ['role_code'], unique=True)

    if 'users' not in existing:
        op.create_table(
            'users',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('username', sa.String(length=50), nullable=False),
            sa.Column('password', sa.String(length=255), nullable=False, comment='bcrypt 哈希'),
            sa.Column('email', sa.String(length=100), nullable=False),
            sa.Column('role', sa.Integer(), nullable=False, comment='角色，对应 roles.role_code'),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_users_email'), 'users', ['email'], unique=True)
        op.create_index(op.f('ix_users_id'), 'users', ['id'], unique=False)
        op.create_index(op.f('ix_users_username'), 'users', ['username'], unique=True)

    if 'employees' not in existing:
        op.create_table(
            'employees',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=True, comment='关联的登录账号 users.id'),
            sa.Column('name', sa.String(length=100), nullable=False),
            sa.Column('gender', sa.String(length=10), nullable=True),
            sa.Column('birthday', sa.DateTime(timezone=True), nullable=True),
            sa.Column('phone', sa.String(length=20), nullable=True),
            sa.Column('email', sa.String(length=100), nullable=False, comment='邮箱，与 users.email 一致'),
            sa.Column('dept_code', sa.String(length=50), nullable=True),
            sa.Column('department_name', sa.String(length=100), nullable=True, comment='冗余的部门名，随 dept_code 同步'),
            sa.Column('position', sa.String(length=100), nullable=True),
            sa.Column('hire_date', sa.DateTime(timezone=True), nullable=True),
            sa.Column('confirmation_date', sa.DateTime(timezone=True), nullable=True),
            sa.Column('resignation_date', sa.DateTime(timezone=True), nullable=True),
            sa.Column('status', sa.Integer(), nullable=False, comment='在职状态: 0-离职, 1-在职'),
            sa.Column('salary', sa.Integer(), nullable=True),
            sa.Column('education', sa.String(length=50), nullable=True),
            sa.Column('approver_id', sa.Integer(), nullable=True, comment='上级领导人'),
            sa.Column('creator_id', sa.Integer(), nullable=True),
            sa.Column('updater_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(['approver_id'], ['employees.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['dept_code'], ['departments.dept_code'], ondelete='RESTRICT'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('email'),
            sa.UniqueConstraint('user_id'),
        )
        op.create_index(op.f('ix_employees_approver_id'), 'employees', ['approver_id'], unique=False)
        op.create_index(op.f('ix_employees_dept_code'), 'employees', ['dept_code'], unique=False)
        op.create_index(op.f('ix_employees_id'), 'employees', ['id'], unique=False)
        op.create_index(op.f('ix_employees_name'), 'employees', ['name'], unique=False)
        op.create_index(op.f('ix_employees_phone'), 'employees', ['phone'], unique=False)
        op.create_index(op.f('ix_employees_status'), 'employees', ['status'], unique=False)

    if 'role_menus' not in existing:
        op.create_table(
            'role_menus',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('role_id', sa.Integer(), nullable=False),
            sa.Column('menu_id', sa.Integer(), nullable=False),
            sa.Column('creator_id', sa.Integer(), nullable=True),
            sa.Column('updater_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(['menu_id'], ['menus.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('role_id', 'menu_id', name='uk_role_menus_role_menu'),
        )
        op.create_index(op.f('ix_role_menus_id'), 'role_menus', ['id'], unique=False)
        op.create_index(op.f('ix_role_menus_menu_id'), 'role_menus', ['menu_id'], unique=False)
        op.create_index(op.f('ix_role_menus_role_id'), 'role_menus', ['role_id'], unique=False)

    if 'clock_records' not in existing:
        op.create_table(
            'clock_records',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('employee_id', sa.Integer(), nullable=False),
            sa.Column('employee_name', sa.String(length=100), nullable=True),
            sa.Column('clock_in_time', sa.DateTime(timezone=True), nullable=True),
            sa.Column('clock_out_time', sa.DateTime(timezone=True), nullable=True),
            sa.Column('date', sa.Date(), nullable=False, comment='打卡日期'),
            sa.Column('status', sa.Integer(), nullable=True, comment='0-未完成 1-已上班打卡 2-已完成'),
            sa.Column('remark', sa.String(length=500), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('employee_id', 'date', name='uk_clock_employee_date'),
        )
        op.create_index(op.f('ix_clock_records_date'), 'clock_records', ['date'], unique=False)
        op.create_index(op.f('ix_clock_records_employee_id'), 'clock_records', ['employee_id'], unique=False)
        op.create_index(op.f('ix_clock_records_id'), 'clock_records', ['id'], unique=False)

    if 'leave_applications' not in existing:
        op.create_table(
            'leave_applications',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('employee_id', sa.Integer(), nullable=False),
            sa.Column('employee_name', sa.String(length=100), nullable=True),
            sa.Column('leave_type', sa.Integer(), nullable=False, comment='0-事假 1-病假 2-年假 3-婚假 4-产假 5-其他'),
            sa.Column('start_date', sa.DateTime(timezone=True), nullable=False),
            sa.Column('end_date', sa.DateTime(timezone=True), nullable=False),
            sa.Column('reason', sa.String(length=500), nullable=True),
            sa.Column('status', sa.Integer(), nullable=True, comment='0-待审批 1-已批准 2-已拒绝'),
            sa.Column('approver_id', sa.Integer(), nullable=True),
            sa.Column('approver_name', sa.String(length=100), nullable=True),
            sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(['approver_id'], ['employees.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['employee_id'], ['employees.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_leave_applications_approver_id'), 'leave_applications', ['approver_id'], unique=False)
        op.create_index(op.f('ix_leave_applications_employee_id'), 'leave_applications', ['employee_id'], unique=False)
        op.create_index(op.f('ix_leave_applications_id'), 'leave_applications', ['id'], unique=False)
        op.create_index(op.f('ix_leave_applications_status'), 'leave_applications', ['status'], unique=False)

    if 'overtime_requests' not in existing:
        op.create_table(
            'overtime_requests',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False, comment='申请人，引用 employees.id'),
            sa.Column('user_name', sa.String(length=100), nullable=False),
            sa.Column('overtime_date', sa.Date(), nullable=False),
            sa.Column('start_time', sa.Time(), nullable=False),
            sa.Column('end_time', sa.Time(), nullable=False),
            sa.Column('reason', sa.String(length=500), nullable=True),
            sa.Column('status', sa.Integer(), nullable=True, comment='0-待审批 1-已批准 2-已拒绝'),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(['user_id'], ['employees.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index(op.f('ix_overtime_requests_id'), 'overtime_requests', ['id'], unique=False)
        op.create_index(op.f('ix_overtime_requests_user_id'), 'overtime_requests', ['user_id'], unique=False)


def downgrade() -> None:
    """故意不做任何事：基线之前没有更早的版本，删表会丢掉全部业务数据。"""
