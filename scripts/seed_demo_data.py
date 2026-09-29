"""写入 HR 演示数据（人员 / 请假 / 打卡 / 加班）。

用法：
  python scripts/seed_demo_data.py

约定：
- 所有账号密码均为 123456（bcrypt）
- 演示邮箱统一用 *@demo.hr.local，可重复执行（按 username/email 跳过已存在）
- 不删改现有业务数据，只追加演示数据；会把已有账号密码也重置为 123456（方便联调）
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta, time
from pathlib import Path

import bcrypt
from sqlalchemy import text

# 保证可以从项目根目录导入 app.*
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db.connection import engine  # noqa: E402

PASSWORD_PLAIN = "123456"
PASSWORD_HASH = bcrypt.hashpw(PASSWORD_PLAIN.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
EMAIL_DOMAIN = "demo.hr.local"

# username, name, role_code, dept_code, position, gender, phone_suffix, salary, education
# role: 0 超管 / 1 管理员 / 2 员工
PEOPLE = [
    ("liwei", "李伟", 1, "1000001", "研发经理", "男", "01", 22000, "本科"),
    ("wangfang", "王芳", 1, "1000004", "产品经理", "女", "02", 20000, "硕士"),
    ("chenhao", "陈浩", 2, "1000001", "前端工程师", "男", "03", 16000, "本科"),
    ("liuna", "刘娜", 2, "1000001", "后端工程师", "女", "04", 17000, "本科"),
    ("zhaolei", "赵磊", 2, "1000001", "算法工程师", "男", "05", 19000, "硕士"),
    ("sunyu", "孙雨", 2, "1000002", "测试工程师", "女", "06", 14000, "本科"),
    ("zhouming", "周明", 2, "1000002", "测试主管", "男", "07", 18000, "本科"),
    ("wuxue", "吴雪", 2, "1000003", "运营专员", "女", "08", 12000, "本科"),
    ("zhengkai", "郑凯", 2, "1000003", "运营经理", "男", "09", 18000, "本科"),
    ("fengjie", "冯洁", 2, "1000004", "产品助理", "女", "10", 11000, "本科"),
    ("huangtao", "黄涛", 2, "1000004", "UI设计师", "男", "11", 15000, "本科"),
    ("linyan", "林燕", 2, "1000005", "会计", "女", "12", 13000, "本科"),
    ("xujun", "徐军", 2, "1000005", "财务主管", "男", "13", 17000, "硕士"),
    ("gaoxin", "高欣", 2, "1000001", "全栈工程师", "女", "14", 18000, "本科"),
    ("maqiang", "马强", 2, "1000001", "运维工程师", "男", "15", 15000, "大专"),
]

DEPT_NAME = {
    "1000000": "毒蘑菇有限公司",
    "1000001": "研发部",
    "1000002": "测试部门",
    "1000003": "运营部",
    "1000004": "产品部",
    "1000005": "财务部",
}


def _hash() -> str:
    # 每人独立 salt，避免库里一长串相同哈希看着像 bug
    return bcrypt.hashpw(PASSWORD_PLAIN.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def reset_existing_passwords(conn) -> int:
    """联调方便：现有账号也统一成 123456。"""
    result = conn.execute(
        text("UPDATE users SET password = :pwd, updated_at = NOW()"),
        {"pwd": _hash()},
    )
    return result.rowcount or 0


def ensure_person(conn, person) -> dict:
    username, name, role, dept_code, position, gender, phone_sfx, salary, education = person
    email = f"{username}@{EMAIL_DOMAIN}"
    phone = f"1390000{phone_sfx.zfill(4)}"

    existing = conn.execute(
        text("SELECT id FROM users WHERE username = :u OR email = :e LIMIT 1"),
        {"u": username, "e": email},
    ).fetchone()

    if existing:
        user_id = existing.id
        emp = conn.execute(
            text("SELECT id, name FROM employees WHERE user_id = :uid LIMIT 1"),
            {"uid": user_id},
        ).fetchone()
        if emp:
            return {
                "username": username,
                "user_id": user_id,
                "employee_id": emp.id,
                "name": emp.name,
                "created": False,
            }
        # 有账号无员工档案：补建
        hire = date.today() - timedelta(days=180 + int(phone_sfx) * 7)
        conn.execute(
            text(
                """
                INSERT INTO employees
                  (user_id, name, gender, birthday, phone, email, dept_code, department_name,
                   position, hire_date, status, salary, education, creator_id, updater_id,
                   created_at, updated_at)
                VALUES
                  (:user_id, :name, :gender, :birthday, :phone, :email, :dept_code, :dept_name,
                   :position, :hire_date, 1, :salary, :education, 1, 1, NOW(), NOW())
                """
            ),
            {
                "user_id": user_id,
                "name": name,
                "gender": gender,
                "birthday": datetime(1990 + int(phone_sfx) % 10, (int(phone_sfx) % 12) + 1, 15),
                "phone": phone,
                "email": email,
                "dept_code": dept_code,
                "dept_name": DEPT_NAME.get(dept_code, ""),
                "position": position,
                "hire_date": hire,
                "salary": salary,
                "education": education,
            },
        )
        emp_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()
        return {
            "username": username,
            "user_id": user_id,
            "employee_id": emp_id,
            "name": name,
            "created": True,
        }

    conn.execute(
        text(
            """
            INSERT INTO users (username, password, email, role, created_at, updated_at)
            VALUES (:username, :password, :email, :role, NOW(), NOW())
            """
        ),
        {
            "username": username,
            "password": _hash(),
            "email": email,
            "role": role,
        },
    )
    user_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()

    hire = date.today() - timedelta(days=90 + int(phone_sfx) * 11)
    conn.execute(
        text(
            """
            INSERT INTO employees
              (user_id, name, gender, birthday, phone, email, dept_code, department_name,
               position, hire_date, status, salary, education, creator_id, updater_id,
               created_at, updated_at)
            VALUES
              (:user_id, :name, :gender, :birthday, :phone, :email, :dept_code, :dept_name,
               :position, :hire_date, 1, :salary, :education, 1, 1, NOW(), NOW())
            """
        ),
        {
            "user_id": user_id,
            "name": name,
            "gender": gender,
            "birthday": datetime(1988 + int(phone_sfx) % 12, (int(phone_sfx) % 12) + 1, 10),
            "phone": phone,
            "email": email,
            "dept_code": dept_code,
            "dept_name": DEPT_NAME.get(dept_code, ""),
            "position": position,
            "hire_date": hire,
            "salary": salary,
            "education": education,
        },
    )
    emp_id = conn.execute(text("SELECT LAST_INSERT_ID()")).scalar()
    return {
        "username": username,
        "user_id": user_id,
        "employee_id": emp_id,
        "name": name,
        "created": True,
    }


def wire_approvers(conn, people: list[dict]) -> None:
    """给普通员工挂上部门经理作为审批人。"""
    by_username = {p["username"]: p for p in people}
    # 部门默认审批人
    managers = {
        "1000001": by_username.get("liwei"),
        "1000002": by_username.get("zhouming"),
        "1000003": by_username.get("zhengkai"),
        "1000004": by_username.get("wangfang"),
        "1000005": by_username.get("xujun"),
    }
    # 也挂到现有员工（yangjia / 张三）
    existing = conn.execute(
        text("SELECT id, name, dept_code, approver_id FROM employees")
    ).fetchall()
    for row in existing:
        mgr = managers.get(row.dept_code)
        if not mgr or row.id == mgr["employee_id"]:
            continue
        if row.approver_id:
            continue
        conn.execute(
            text("UPDATE employees SET approver_id = :aid, updated_at = NOW() WHERE id = :id"),
            {"aid": mgr["employee_id"], "id": row.id},
        )


def seed_leaves(conn, people: list[dict]) -> int:
    by_u = {p["username"]: p for p in people}
    mgr_rd = by_u["liwei"]
    mgr_pd = by_u["wangfang"]
    samples = [
        (by_u["chenhao"], 2, -3, -2, "年假回家", 1, mgr_rd),
        (by_u["liuna"], 1, -1, 0, "感冒请假", 0, mgr_rd),
        (by_u["zhaolei"], 0, 2, 2, "处理私事", 0, mgr_rd),
        (by_u["sunyu"], 2, -10, -8, "旅游年假", 1, by_u["zhouming"]),
        (by_u["wuxue"], 0, 5, 5, "办理证件", 2, by_u["zhengkai"]),
        (by_u["fengjie"], 3, 20, 24, "婚假", 0, mgr_pd),
        (by_u["huangtao"], 1, -5, -5, "身体不适", 1, mgr_pd),
        (by_u["gaoxin"], 0, 1, 1, "家里有事", 0, mgr_rd),
        (by_u["maqiang"], 5, -2, -2, "其他事务", 1, mgr_rd),
        (by_u["linyan"], 2, 8, 9, "年假", 0, by_u["xujun"]),
    ]
    inserted = 0
    for emp, leave_type, start_off, end_off, reason, status, approver in samples:
        start = date.today() + timedelta(days=start_off)
        end = date.today() + timedelta(days=end_off)
        exists = conn.execute(
            text(
                """
                SELECT id FROM leave_applications
                WHERE employee_id = :eid AND start_date = :s AND end_date = :e
                LIMIT 1
                """
            ),
            {"eid": emp["employee_id"], "s": start, "e": end},
        ).fetchone()
        if exists:
            continue
        approved_at = datetime.now() if status in (1, 2) else None
        conn.execute(
            text(
                """
                INSERT INTO leave_applications
                  (employee_id, employee_name, leave_type, start_date, end_date, reason,
                   status, approver_id, approver_name, approved_at, created_at, updated_at)
                VALUES
                  (:eid, :ename, :lt, :s, :e, :reason,
                   :status, :aid, :aname, :approved_at, NOW(), NOW())
                """
            ),
            {
                "eid": emp["employee_id"],
                "ename": emp["name"],
                "lt": leave_type,
                "s": start,
                "e": end,
                "reason": reason,
                "status": status,
                "aid": approver["employee_id"],
                "aname": approver["name"],
                "approved_at": approved_at,
            },
        )
        inserted += 1
    return inserted


def seed_clocks(conn, people: list[dict]) -> int:
    staff = [p for p in people if p["username"] not in ("liwei", "wangfang")][:10]
    inserted = 0
    for day_offset in range(0, 7):
        d = date.today() - timedelta(days=day_offset)
        if d.weekday() >= 5:  # 周末少造一点
            continue
        for i, emp in enumerate(staff):
            exists = conn.execute(
                text(
                    "SELECT id FROM clock_records WHERE employee_id = :eid AND date = :d LIMIT 1"
                ),
                {"eid": emp["employee_id"], "d": d},
            ).fetchone()
            if exists:
                continue
            # 偶发缺卡 / 只打上班
            if day_offset == 1 and i % 5 == 0:
                continue
            cin = datetime.combine(d, time(9, i % 20))
            if day_offset == 2 and i % 4 == 0:
                cout = None
                status = 1
            else:
                cout = datetime.combine(d, time(18, 10 + (i % 30)))
                status = 2
            conn.execute(
                text(
                    """
                    INSERT INTO clock_records
                      (employee_id, employee_name, clock_in_time, clock_out_time, date,
                       status, remark, created_at, updated_at)
                    VALUES
                      (:eid, :ename, :cin, :cout, :d, :status, NULL, NOW(), NOW())
                    """
                ),
                {
                    "eid": emp["employee_id"],
                    "ename": emp["name"],
                    "cin": cin,
                    "cout": cout,
                    "d": d,
                    "status": status,
                },
            )
            inserted += 1
    return inserted


def seed_overtime(conn, people: list[dict]) -> int:
    by_u = {p["username"]: p for p in people}
    samples = [
        (by_u["chenhao"], -1, "19:00:00", "22:00:00", "版本上线", 1),
        (by_u["liuna"], -2, "18:30:00", "21:00:00", "接口联调", 0),
        (by_u["zhaolei"], 0, "20:00:00", "23:00:00", "模型训练", 0),
        (by_u["huangtao"], -3, "19:00:00", "21:30:00", "设计稿赶工", 2),
        (by_u["maqiang"], -4, "22:00:00", "23:30:00", "机房巡检", 1),
        (by_u["gaoxin"], 1, "18:00:00", "20:00:00", "紧急缺陷修复", 0),
    ]
    inserted = 0
    for emp, day_off, start_t, end_t, reason, status in samples:
        od = date.today() + timedelta(days=day_off)
        exists = conn.execute(
            text(
                """
                SELECT id FROM overtime_requests
                WHERE user_id = :eid AND overtime_date = :d AND start_time = :st
                LIMIT 1
                """
            ),
            {"eid": emp["employee_id"], "d": od, "st": start_t},
        ).fetchone()
        if exists:
            continue
        conn.execute(
            text(
                """
                INSERT INTO overtime_requests
                  (user_id, user_name, overtime_date, start_time, end_time, reason,
                   status, created_at, updated_at)
                VALUES
                  (:eid, :ename, :d, :st, :et, :reason, :status, NOW(), NOW())
                """
            ),
            {
                "eid": emp["employee_id"],
                "ename": emp["name"],
                "d": od,
                "st": start_t,
                "et": end_t,
                "reason": reason,
                "status": status,
            },
        )
        inserted += 1
    return inserted


def main() -> int:
    with engine.begin() as conn:
        # 确认部门存在
        dept_count = conn.execute(text("SELECT COUNT(*) FROM departments")).scalar()
        if not dept_count:
            print("departments 为空，请先初始化部门数据后再跑本脚本。")
            return 1

        reset_n = reset_existing_passwords(conn)
        print(f"已将现有 {reset_n} 个账号密码重置为 {PASSWORD_PLAIN}")

        people = []
        created = 0
        for person in PEOPLE:
            row = ensure_person(conn, person)
            people.append(row)
            if row["created"]:
                created += 1
                print(f"  + 员工 {row['name']} ({row['username']}) emp#{row['employee_id']}")
            else:
                print(f"  · 已存在 {row['name']} ({row['username']}) emp#{row['employee_id']}")

        wire_approvers(conn, people)
        leave_n = seed_leaves(conn, people)
        clock_n = seed_clocks(conn, people)
        ot_n = seed_overtime(conn, people)

        print("\n完成：")
        print(f"  新建员工账号: {created}")
        print(f"  新增请假: {leave_n}")
        print(f"  新增打卡: {clock_n}")
        print(f"  新增加班: {ot_n}")
        print(f"\n全部演示账号密码: {PASSWORD_PLAIN}")
        print("示例登录：liwei / chenhao / wangfang（密码 123456）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
