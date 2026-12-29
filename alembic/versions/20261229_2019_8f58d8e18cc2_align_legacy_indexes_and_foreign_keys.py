"""align legacy indexes and foreign keys

Revision ID: 8f58d8e18cc2
Revises: c13b1f05bcd5
Create Date: 2026-12-29 20:19:46.846348

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8f58d8e18cc2'
down_revision: Union[str, Sequence[str], None] = 'c13b1f05bcd5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# (表, 旧名, 新名, 列, 是否唯一)。改名不重建索引，也不受外键占用限制
RENAME_INDEXES = [
    ("clock_records", "idx_date", "ix_clock_records_date", ["date"], False),
    ("clock_records", "idx_employee_id", "ix_clock_records_employee_id", ["employee_id"], False),
    ("employees", "idx_employees_approver_id", "ix_employees_approver_id", ["approver_id"], False),
    ("employees", "ix_employees_department_id", "ix_employees_dept_code", ["dept_code"], False),
    ("leave_applications", "idx_employee_id", "ix_leave_applications_employee_id", ["employee_id"], False),
    ("leave_applications", "idx_leave_approver_id", "ix_leave_applications_approver_id", ["approver_id"], False),
    ("leave_applications", "idx_status", "ix_leave_applications_status", ["status"], False),
    ("overtime_requests", "idx_overtime_user_id", "ix_overtime_requests_user_id", ["user_id"], False),
    ("roles", "uk_roles_role_code", "ix_roles_role_code", ["role_code"], True),
]

# 模型里有、旧库里缺的索引
ADD_INDEXES = [
    ("clock_records", "ix_clock_records_id", ["id"]),
    ("employees", "ix_employees_status", ["status"]),
    ("leave_applications", "ix_leave_applications_id", ["id"]),
    ("overtime_requests", "ix_overtime_requests_id", ["id"]),
    ("roles", "ix_roles_id", ["id"]),
]

# 与 ix_roles_role_code 重复
DROP_INDEXES = [("roles", "idx_role_code")]

# (表, 约束名, 列, 引用表, 引用列, ondelete)。旧库多写了 ON UPDATE RESTRICT，与 MySQL 默认行为
# 相同，但会被 autogenerate 当成差异，所以重建成不带 ON UPDATE 的形式
FOREIGN_KEYS = [
    ("clock_records", "fk_clock_employee", "employee_id", "employees", "id", "CASCADE"),
    ("employees", "fk_employees_approver", "approver_id", "employees", "id", "SET NULL"),
    ("employees", "fk_employees_dept", "dept_code", "departments", "dept_code", "RESTRICT"),
    ("employees", "fk_employees_user", "user_id", "users", "id", "SET NULL"),
    ("leave_applications", "fk_leave_approver", "approver_id", "employees", "id", "SET NULL"),
    ("leave_applications", "fk_leave_employee", "employee_id", "employees", "id", "CASCADE"),
    ("overtime_requests", "fk_overtime_employee", "user_id", "employees", "id", "CASCADE"),
    ("role_menus", "fk_role_menus_menu", "menu_id", "menus", "id", "CASCADE"),
    ("role_menus", "fk_role_menus_role", "role_id", "roles", "id", "CASCADE"),
]

# (表, 列, 是否可空, 注释)
COLUMNS = [
    ("clock_records", "status", True, "0-未完成 1-已上班打卡 2-已完成"),
    ("employees", "department_name", True, "冗余的部门名，随 dept_code 同步"),
    ("employees", "approver_id", True, "上级领导人"),
    ("leave_applications", "leave_type", False, "0-事假 1-病假 2-年假 3-婚假 4-产假 5-其他"),
    ("leave_applications", "status", True, "0-待审批 1-已批准 2-已拒绝"),
    ("overtime_requests", "status", True, "0-待审批 1-已批准 2-已拒绝"),
    ("roles", "role_id", True, "父角色 ID"),
    ("users", "password", False, "bcrypt 哈希"),
    ("users", "role", False, "角色，对应 roles.role_code"),
]


def upgrade() -> None:
    """把手工建表时期的旧库对齐到 ORM 模型，不改动业务数据。

    每一步都先检查现状，只处理有差异的部分：用基线迁移新建的库本来就一致，会全部跳过；
    MySQL 的 DDL 不能回滚，中途失败后也可以直接重跑。
    """
    # 离线模式（--sql）没有连接可供检查。基线在离线模式下按空库输出，空库无需对齐
    if op.get_context().as_sql:
        return

    inspector = sa.inspect(op.get_bind())
    tables = {row[0] for row in RENAME_INDEXES + ADD_INDEXES + FOREIGN_KEYS + COLUMNS}
    indexes = {t: {i["name"] for i in inspector.get_indexes(t)} for t in tables}
    foreign_keys = {
        (t, fk["constrained_columns"][0]): fk for t in tables for fk in inspector.get_foreign_keys(t)
    }
    columns = {(t, c["name"]): c for t in tables for c in inspector.get_columns(t)}

    for table, old, new, cols, unique in RENAME_INDEXES:
        if new in indexes[table]:
            continue
        if old in indexes[table]:
            op.execute(f"ALTER TABLE `{table}` RENAME INDEX `{old}` TO `{new}`")
        else:
            op.create_index(new, table, cols, unique=unique)

    for table, name, cols in ADD_INDEXES:
        if name not in indexes[table]:
            op.create_index(name, table, cols, unique=False)

    for table, name in DROP_INDEXES:
        if name in indexes[table]:
            op.drop_index(name, table_name=table)

    for table, name, col, ref_table, ref_col, ondelete in FOREIGN_KEYS:
        current = foreign_keys.get((table, col))
        if current and not current["options"].get("onupdate"):
            continue
        if current:
            op.drop_constraint(current["name"], table, type_="foreignkey")
        op.create_foreign_key(name, table, ref_table, [col], [ref_col], ondelete=ondelete)

    for table, name, nullable, comment in COLUMNS:
        current = columns[(table, name)]
        if current["nullable"] == nullable and current["comment"] == comment:
            continue
        default = current["default"]
        op.alter_column(
            table,
            name,
            existing_type=current["type"],
            existing_nullable=current["nullable"],
            existing_server_default=sa.text(default) if default is not None else None,
            nullable=nullable,
            comment=comment,
        )


def downgrade() -> None:
    """故意不做任何事：这次只统一命名和注释，旧代码同样能用，不需要还原。"""
