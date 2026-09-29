'''
数据库初始化脚本，用于创建数据库表结构

用法：
  python3 init_db.py                    # 创建所有表
  python3 init_db.py user employee      # 只创建指定的表

可用的表名：
  conversation  conversations
  user          users
  role          roles
  department    departments
  employee      employees
  menu          menus
  role_menu     role_menus
  leave         leave_applications
  clock         clock_records
  overtime      overtime_requests

建表顺序按外键依赖排列（users/departments/roles/menus 在前），逐个创建时请自行
保证被依赖的表已存在。
'''

import sys

from app.db.connection import engine
from app.models.conversation import Conversation
from app.models.hr import (
    ClockRecord,
    Department,
    Employee,
    LeaveApplication,
    Menu,
    OvertimeRequest,
    Role,
    RoleMenu,
    User,
)

# 顺序即建表顺序：被外键引用的表必须排在前面
TABLES = {
    "conversation": Conversation,
    "user": User,
    "role": Role,
    "department": Department,
    "menu": Menu,
    "employee": Employee,
    "role_menu": RoleMenu,
    "leave": LeaveApplication,
    "clock": ClockRecord,
    "overtime": OvertimeRequest,
}


def create_table(name: str) -> None:
    model = TABLES[name]
    model.__table__.create(bind=engine, checkfirst=True)
    print(f"{model.__tablename__} 表创建成功！")


def init_db(tables=None):
    if not tables:
        for name in TABLES:
            create_table(name)
        print("\n所有数据库表创建完成！")
        return

    unknown = [t for t in tables if t not in TABLES]
    for name in unknown:
        print(f"未知的表名: {name}（可用: {', '.join(TABLES)}）")

    # 按 TABLES 里声明的顺序建，避免用户传参顺序违反外键依赖
    for name in TABLES:
        if name in tables:
            create_table(name)
    print("\n指定的数据库表创建完成！")


if __name__ == "__main__":
    init_db(sys.argv[1:])
