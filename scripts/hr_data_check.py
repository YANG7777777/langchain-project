"""员工管理数据体检脚本（只读）

在执行 migrations/001_fix_hr_schema.sql 之前跑一遍，确认要清理的脏数据范围；
迁移之后再跑一遍，所有检查项都应该是 ok。

用法：
  ./venv/bin/python scripts/hr_data_check.py
"""

import os
import sys

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))

CHECKS = [
    ("clock_records: date 非法", "SELECT id, employee_id, `date` FROM clock_records WHERE STR_TO_DATE(`date`, '%Y-%m-%d') IS NULL"),
    ("clock_records: employee_id 悬空", "SELECT id, employee_id FROM clock_records cr WHERE NOT EXISTS (SELECT 1 FROM employees e WHERE e.id = cr.employee_id)"),
    ("clock_records: (employee_id,date) 重复", "SELECT employee_id, `date`, COUNT(*) c FROM clock_records GROUP BY employee_id, `date` HAVING c > 1"),
    ("leave_applications: employee_id 悬空", "SELECT id, employee_id, employee_name FROM leave_applications la WHERE NOT EXISTS (SELECT 1 FROM employees e WHERE e.id = la.employee_id)"),
    ("leave_applications: approver_id 悬空", "SELECT id, approver_id FROM leave_applications la WHERE approver_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM employees e WHERE e.id = la.approver_id)"),
    ("overtime_requests: user_id 悬空", "SELECT id, user_id, user_name FROM overtime_requests o WHERE NOT EXISTS (SELECT 1 FROM employees e WHERE e.id = o.user_id)"),
    ("employees: approver_id 悬空", "SELECT id, name, approver_id FROM employees e WHERE approver_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM employees x WHERE x.id = e.approver_id)"),
    ("employees: dept_code 悬空", "SELECT id, name, dept_code FROM employees e WHERE dept_code IS NOT NULL AND NOT EXISTS (SELECT 1 FROM departments d WHERE d.dept_code = e.dept_code)"),
    ("employees: email 重复", "SELECT email, COUNT(*) c FROM employees WHERE email IS NOT NULL GROUP BY email HAVING c > 1"),
    ("employees: email 为空", "SELECT id, name FROM employees WHERE email IS NULL OR email = ''"),
    ("employees: status 为 NULL", "SELECT id, name FROM employees WHERE status IS NULL"),
    ("employees: 按 email 匹配不到 users(user_id 回填不了)", "SELECT id, name, email FROM employees e WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.email = e.email)"),
    ("employees: 多个员工指向同一 user(唯一约束会失败)", "SELECT u.id uid, COUNT(*) c FROM employees e JOIN users u ON u.email = e.email GROUP BY u.id HAVING c > 1"),
    ("roles: role_code 重复", "SELECT role_code, COUNT(*) c FROM roles GROUP BY role_code HAVING c > 1"),
    ("role_menus: (role_id,menu_id) 重复", "SELECT role_id, menu_id, COUNT(*) c FROM role_menus GROUP BY role_id, menu_id HAVING c > 1"),
    ("role_menus: role_id 悬空", "SELECT id, role_id FROM role_menus rm WHERE NOT EXISTS (SELECT 1 FROM roles r WHERE r.id = rm.role_id)"),
    ("role_menus: menu_id 悬空", "SELECT id, menu_id FROM role_menus rm WHERE NOT EXISTS (SELECT 1 FROM menus m WHERE m.id = rm.menu_id)"),
]

TABLES = ["users", "employees", "departments", "roles", "leave_applications",
          "clock_records", "overtime_requests", "menus", "role_menus"]


def main() -> int:
    engine = create_engine(os.getenv("DATABASE_URL"), connect_args={"connect_timeout": 5})
    dirty = 0

    with engine.connect() as conn:
        existing = {r[0] for r in conn.execute(text("SHOW TABLES"))}

        for label, sql in CHECKS:
            rows = [dict(r._mapping) for r in conn.execute(text(sql))]
            print(f"[{'!!' if rows else 'ok'}] {label} -> {len(rows)} 行")
            for row in rows:
                print(f"        {row}")
            dirty += len(rows)

        if "take_off" in existing:
            rows = [dict(r._mapping) for r in conn.execute(text("SELECT * FROM take_off"))]
            print(f"[--] take_off(废弃表) -> {len(rows)} 行")
            for row in rows:
                print(f"        {row}")
        else:
            print("[ok] take_off(废弃表) 已删除")

        print("\n总行数:")
        for table in TABLES:
            print(f"  {table}: {conn.execute(text(f'SELECT COUNT(*) FROM {table}')).scalar()}")

    print(f"\n脏数据合计 {dirty} 行")
    return 0


if __name__ == "__main__":
    sys.exit(main())
