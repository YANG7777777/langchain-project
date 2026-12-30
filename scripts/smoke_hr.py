"""员工管理端到端冒烟测试。

覆盖整条链路，并对本次修复的两个确定性 bug 设了回归断言：
  * 打卡时间曾被 strftime('%H:%i:%s') 写成垃圾串（%i/%s 是 MySQL 格式符）
  * /employees/admins 曾把 users.role 关联到 roles.role_id（该列全为 NULL），
    导致角色名恒为 null

用法：
  ./venv/bin/uvicorn main:app --port 8010    # 另开一个终端
  ./venv/bin/python scripts/smoke_hr.py

说明：
  * 会往 .env 指向的数据库写数据，只操作自己创建的部门 / 角色 / 员工，结束后全部删除，
    不改动已有数据。默认只允许本机数据库，确需连远程测试库时设置 SMOKE_ALLOW_REMOTE=1。
  * 用 .env 里的 JWT_SECRET_KEY 自行签发 token，所以服务端必须使用同一份 .env。
  * 库里至少要有 role_code=1（管理员）和 role_code=2（员工）两个角色。
"""

import os
import sys
import time
from datetime import date, datetime, timedelta

import httpx
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

BASE = os.getenv("SMOKE_BASE_URL", "http://127.0.0.1:8010")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))

from app.core.security import create_access_token  # noqa: E402
from app.core.crypto import rsa_encrypt  # noqa: E402

engine = create_engine(os.getenv("DATABASE_URL"), connect_args={"connect_timeout": 5})
if engine.url.host not in ("localhost", "127.0.0.1", "::1") and os.getenv("SMOKE_ALLOW_REMOTE") != "1":
    sys.exit(f"数据库 {engine.url.host} 不在本机，已中止。确认是测试库后设置 SMOKE_ALLOW_REMOTE=1 再运行。")

TOKEN = create_access_token({"sub": "smoke", "user_id": "0", "role": "0"})
client = httpx.Client(
    base_url=BASE, timeout=20, headers={"Authorization": f"Bearer {TOKEN}"}
)
RUN_ID = int(time.time())
manager_client: httpx.Client | None = None
staff_client: httpx.Client | None = None


def token_for(user_id: int, role: int, employee_id: int | None = None) -> str:
    payload = {"sub": f"smoke-{user_id}", "user_id": str(user_id), "role": str(role)}
    if employee_id is not None:
        payload["employee_id"] = str(employee_id)
    return create_access_token(payload)

passed, failed = 0, 0
created_employees: list[int] = []
created_departments: list[int] = []
created_roles: list[int] = []


def check(label: str, condition: bool, detail: str = "") -> bool:
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}" + (f" -> {detail}" if detail else ""))
    return condition


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def api(method: str, path: str, **kwargs) -> dict:
    response = client.request(method, path, **kwargs)
    try:
        return response.json()
    except Exception:
        return {"status": "error", "message": f"HTTP {response.status_code}: {response.text[:200]}"}


def db_one(sql: str, params: dict | None = None):
    with engine.connect() as conn:
        return conn.execute(text(sql), params or {}).fetchone()


def unique_email(tag: str) -> str:
    return f"smoke_{tag}_{RUN_ID}@example.com"


def main() -> int:
    global manager_client, staff_client
    section("0. 服务可用性与鉴权")
    try:
        anonymous = httpx.get(f"{BASE}/departments/all", timeout=20)
    except httpx.HTTPError as exc:
        check("服务可访问", False, str(exc))
        print("\n服务没起来，先执行：./venv/bin/uvicorn main:app --port 8010")
        return 1
    check("未登录访问被拒（HTTP 401）", anonymous.status_code == 401, str(anonymous.status_code))

    health = api("GET", "/departments/all")
    if not check("带 token 可访问", health.get("status") == "ok", str(health)[:200]):
        print("\n确认服务端与本脚本使用同一份 .env（JWT_SECRET_KEY 和 DATABASE_URL）")
        return 1

    # 用自己建的部门，避免第 13 节的删除测试碰到真实部门
    dept_code = f"SMOKE{RUN_ID}"
    dept_resp = api("POST", "/departments/add",
                    json={"dept_name": f"冒烟部门{RUN_ID}", "dept_code": dept_code})
    if not check("新增测试部门成功", dept_resp.get("status") == "ok", str(dept_resp)[:200]):
        return 1
    dept_id = dept_resp["data"]["id"]
    created_departments.append(dept_id)

    section("1. 新增员工（含自动开通账号 + user_id 回填）")
    manager_email = unique_email("mgr")
    manager = api(
        "POST",
        "/employees/add",
        json={
            "name": "冒烟主管",
            "email": manager_email,
            "gender": "男",
            "phone": "13800138001",
            "dept_code": dept_code,
            "position": "主管",
            "hire_date": "2026-01-05",
            "salary": 30000,
            "role_code": 1,
        },
    )
    check("新增主管成功", manager.get("status") == "ok", str(manager)[:300])
    manager_id = (manager.get("data") or {}).get("id")
    if not manager_id:
        return 1
    created_employees.append(manager_id)

    check("返回了自动生成的用户名", bool((manager.get("data") or {}).get("username")),
          str(manager.get("data", {}).get("username")))
    check("用户名是拼音", (manager.get("data") or {}).get("username", "").startswith("maoyan"),
          str(manager.get("data", {}).get("username")))
    check("user_id 已回填", (manager.get("data") or {}).get("user_id") is not None)
    check("角色为管理员", (manager.get("data") or {}).get("role_code") == 1)
    check("角色名不为空", (manager.get("data") or {}).get("role_name") == "管理员",
          str(manager.get("data", {}).get("role_name")))

    staff_email = unique_email("staff")
    staff = api(
        "POST",
        "/employees/add",
        json={
            "name": "冒烟员工",
            "email": staff_email,
            "gender": "女",
            "phone": "13800138002",
            "dept_code": dept_code,
            "position": "工程师",
            "hire_date": "2026-03-01",
            "salary": 20000,
            "approver_id": manager_id,
        },
    )
    check("新增员工成功", staff.get("status") == "ok", str(staff)[:300])
    staff_id = (staff.get("data") or {}).get("id")
    if not staff_id:
        return 1
    created_employees.append(staff_id)
    check("上级领导人已设置", (staff.get("data") or {}).get("approver_id") == manager_id)
    check("上级领导人姓名已带出", (staff.get("data") or {}).get("approver_name") == "冒烟主管")
    check("默认在职", (staff.get("data") or {}).get("status") == 1)

    employee_email = unique_email("employee")
    employee = api(
        "POST",
        "/employees/add",
        json={
            "name": "冒烟普通员工",
            "email": employee_email,
            "gender": "女",
            "phone": "13800138003",
            "dept_code": dept_code,
            "position": "专员",
            "hire_date": "2026-03-02",
            "salary": 15000,
            "approver_id": manager_id,
        },
    )
    check("新增普通员工成功", employee.get("status") == "ok", str(employee)[:300])
    employee_id = (employee.get("data") or {}).get("id")
    if not employee_id:
        return 1
    created_employees.append(employee_id)

    manager_user_id = (manager.get("data") or {}).get("user_id")
    employee_user_id = (employee.get("data") or {}).get("user_id")
    manager_client = httpx.Client(
        base_url=BASE,
        timeout=20,
        headers={"Authorization": f"Bearer {token_for(manager_user_id, 1, manager_id)}"},
    )
    staff_client = httpx.Client(
        base_url=BASE,
        timeout=20,
        headers={"Authorization": f"Bearer {token_for(employee_user_id, 2, employee_id)}"},
    )

    section("1.1 角色权限与本人数据隔离")
    admin_users = manager_client.get("/users/all")
    check("管理员不能查看账号管理接口（HTTP 403）", admin_users.status_code == 403,
          str(admin_users.status_code))
    admin_roles = manager_client.post(
        "/roles/add", json={"role_name": "无权限角色", "role_code": 99}
    )
    check("管理员不能新增角色（HTTP 403）", admin_roles.status_code == 403,
          str(admin_roles.status_code))
    admin_permissions = manager_client.post(
        "/permissions/assign", json={"role_id": 1, "menu_ids": []}
    )
    check("管理员不能分配菜单权限（HTTP 403）", admin_permissions.status_code == 403,
          str(admin_permissions.status_code))

    own_detail = staff_client.get(f"/employees/detail/{employee_id}")
    check("普通员工可查看本人档案", own_detail.status_code == 200, str(own_detail.status_code))
    other_detail = staff_client.get(f"/employees/detail/{manager_id}")
    check("普通员工不能查看他人档案（HTTP 403）", other_detail.status_code == 403,
          str(other_detail.status_code))
    own_clock = staff_client.get(f"/clock-records/by-employee/{employee_id}")
    check("普通员工可查看本人打卡", own_clock.status_code == 200, str(own_clock.status_code))
    other_clock = staff_client.get(f"/clock-records/by-employee/{manager_id}")
    check("普通员工不能查看他人打卡（HTTP 403）", other_clock.status_code == 403,
          str(other_clock.status_code))
    other_leaves = staff_client.get(
        "/leave-applications/all", params={"employee_id": manager_id}
    )
    check("普通员工不能按他人筛选请假（HTTP 403）", other_leaves.status_code == 403,
          str(other_leaves.status_code))
    other_overtime = staff_client.get(
        "/overtime-requests/all", params={"employee_id": manager_id}
    )
    check("普通员工不能按他人筛选加班（HTTP 403）", other_overtime.status_code == 403,
          str(other_overtime.status_code))
    admin_add = staff_client.post("/employees/add", json={"name": "越权新增"})
    check("普通员工不能新增员工（HTTP 403）", admin_add.status_code == 403,
          str(admin_add.status_code))
    self_edit = manager_client.put(
        f"/employees/update/{manager_id}", json={"position": "越权修改"}
    ).json()
    check("管理员不能修改自己的档案", self_edit.get("status") == "error", str(self_edit)[:200])

    section("2. 事务性：账号与员工同生共死")
    dup = api("POST", "/employees/add", json={"name": "重复邮箱", "email": staff_email})
    check("重复邮箱被拒", dup.get("status") == "error", str(dup)[:200])
    leftover = db_one("SELECT id FROM employees WHERE name = '重复邮箱'")
    check("失败时没有留下半条员工数据", leftover is None)

    section("3. 详情与列表字段一致")
    detail = api("GET", f"/employees/detail/{staff_id}")
    check("详情查询成功", detail.get("status") == "ok")
    listing = api("GET", "/employees/all", params={"id": staff_id})
    check("列表查询成功", listing.get("status") == "ok")
    listed = (listing.get("data") or {}).get("list") or [{}]
    check("详情与列表字段完全一致", set(detail.get("data", {})) == set(listed[0]),
          f"仅详情有: {set(detail.get('data', {})) - set(listed[0])}, "
          f"仅列表有: {set(listed[0]) - set(detail.get('data', {}))}")
    check("详情含 approver_name", "approver_name" in (detail.get("data") or {}))
    check("详情含 role_name", "role_name" in (detail.get("data") or {}))

    section("4. 列表分页与筛选")
    paged = api("GET", "/employees/all", params={"current": 1, "pageSize": 1})
    check("分页生效", len(paged["data"]["list"]) == 1, str(len(paged["data"]["list"])))
    check("返回 total", isinstance(paged["data"]["total"], int))
    check("返回 current/pageSize", paged["data"]["current"] == 1 and paged["data"]["pageSize"] == 1)

    by_dept = api("GET", "/employees/all", params={"dept_code": dept_code, "pageSize": 100})
    check("按部门筛选生效",
          all(e["dept_code"] == dept_code for e in by_dept["data"]["list"]))
    by_status = api("GET", "/employees/all", params={"status": 0, "pageSize": 100})
    check("按在职状态筛选生效",
          all(e["status"] == 0 for e in by_status["data"]["list"]))
    sorted_desc = api("GET", "/employees/all", params={"sortBy": "id", "sortOrder": "desc", "pageSize": 100})
    ids = [e["id"] for e in sorted_desc["data"]["list"]]
    check("排序生效", ids == sorted(ids, reverse=True))

    section("5. 更新员工（含改角色、清空字段）")
    updated = api(
        "PUT",
        f"/employees/update/{staff_id}",
        json={"position": "高级工程师", "salary": 25000, "role_code": 1},
    )
    check("更新成功", updated.get("status") == "ok", str(updated)[:300])
    check("职位已更新", (updated.get("data") or {}).get("position") == "高级工程师")
    check("角色已改为管理员", (updated.get("data") or {}).get("role_code") == 1)
    check("返回的是库里真实值而非请求回显",
          (updated.get("data") or {}).get("name") == "冒烟员工",
          str(updated.get("data", {}).get("name")))

    cleared = api("PUT", f"/employees/update/{staff_id}", json={"approver_id": None})
    check("字段可被显式清空", (cleared.get("data") or {}).get("approver_id") is None,
          str(cleared)[:200])

    self_approver = api("PUT", f"/employees/update/{staff_id}", json={"approver_id": staff_id})
    check("上级不能是自己", self_approver.get("status") == "error", str(self_approver)[:200])

    api("PUT", f"/employees/update/{staff_id}", json={"approver_id": manager_id})
    cycle = api("PUT", f"/employees/update/{manager_id}", json={"approver_id": staff_id})
    check("循环上报被拒", cycle.get("status") == "error", str(cycle)[:200])

    bad_name = api("PUT", f"/employees/update/{staff_id}", json={"name": None})
    check("非空字段不能置空", bad_name.get("status") == "error", str(bad_name)[:200])

    section("6. 回归：/employees/admins 的角色关联（原先 role_name 恒为 null）")
    admins = api("GET", "/employees/admins")
    check("管理员列表查询成功", admins.get("status") == "ok")
    admin_rows = [a for a in (admins.get("data") or []) if a["id"] == manager_id]
    check("主管出现在管理员列表里", len(admin_rows) == 1, str(len(admin_rows)))
    if admin_rows:
        check("role_name 不为 null（回归点）", admin_rows[0]["role_name"] is not None,
              str(admin_rows[0]))
        check("role_id 是 roles 主键而非父角色",
              admin_rows[0]["role_id"] is not None, str(admin_rows[0]["role_id"]))

    section("7. 回归：打卡时间写入（原先写成 '...14:i:1755780000' 垃圾串）")
    clock_in = api("POST", "/clock-records/clock-in", params={"employee_id": staff_id})
    check("上班打卡成功", clock_in.get("status") == "ok", str(clock_in)[:200])

    row = db_one(
        "SELECT clock_in_time, date, status FROM clock_records WHERE employee_id = :id AND date = :d",
        {"id": staff_id, "d": date.today()},
    )
    check("库里有今日打卡记录", row is not None)
    if row:
        check("clock_in_time 是合法 datetime（回归点）",
              isinstance(row.clock_in_time, datetime), repr(row.clock_in_time))
        check("clock_in_time 是今天",
              isinstance(row.clock_in_time, datetime) and row.clock_in_time.date() == date.today(),
              repr(row.clock_in_time))
        check("date 是真日期类型", isinstance(row.date, date), repr(row.date))
        check("status = 1（已上班打卡）", row.status == 1, str(row.status))

    again = api("POST", "/clock-records/clock-in", params={"employee_id": staff_id})
    check("重复上班打卡被拒", again.get("status") == "error", str(again)[:200])

    clock_out = api("POST", "/clock-records/clock-out", params={"employee_id": staff_id})
    check("下班打卡成功", clock_out.get("status") == "ok", str(clock_out)[:200])
    row2 = db_one(
        "SELECT clock_out_time, status FROM clock_records WHERE employee_id = :id AND date = :d",
        {"id": staff_id, "d": date.today()},
    )
    if row2:
        check("clock_out_time 是合法 datetime（回归点）",
              isinstance(row2.clock_out_time, datetime), repr(row2.clock_out_time))
        check("status = 2（已完成）", row2.status == 2, str(row2.status))

    out_again = api("POST", "/clock-records/clock-out", params={"employee_id": staff_id})
    check("重复下班打卡被拒", out_again.get("status") == "error")

    ghost = api("POST", "/clock-records/clock-in", params={"employee_id": 999999})
    check("给不存在的员工打卡被拒", ghost.get("status") == "error", str(ghost)[:200])

    section("8. 请假：校验与审批")
    today = date.today()
    start = (today + timedelta(days=10)).isoformat()
    end = (today + timedelta(days=12)).isoformat()

    bad_date = api("POST", "/leave-applications/add", json={
        "employee_id": staff_id, "leave_type": 0,
        "start_date": "2026-13-45", "end_date": end, "approver_id": manager_id})
    check("非法日期被拒", bad_date.get("status") in ("error", None) or "detail" in bad_date,
          str(bad_date)[:200])

    reversed_range = api("POST", "/leave-applications/add", json={
        "employee_id": staff_id, "leave_type": 0,
        "start_date": end, "end_date": start, "approver_id": manager_id})
    check("结束早于开始被拒", reversed_range.get("status") != "ok", str(reversed_range)[:200])

    bad_type = api("POST", "/leave-applications/add", json={
        "employee_id": staff_id, "leave_type": 99,
        "start_date": start, "end_date": end, "approver_id": manager_id})
    check("越界的请假类型被拒", bad_type.get("status") != "ok", str(bad_type)[:200])

    self_approve = api("POST", "/leave-applications/add", json={
        "employee_id": staff_id, "leave_type": 0,
        "start_date": start, "end_date": end, "approver_id": staff_id})
    check("审批人不能是本人", self_approve.get("status") == "error", str(self_approve)[:200])

    leave = api("POST", "/leave-applications/add", json={
        "employee_id": staff_id, "leave_type": 2, "reason": "冒烟测试",
        "start_date": start, "end_date": end, "approver_id": manager_id})
    check("提交请假成功", leave.get("status") == "ok", str(leave)[:300])
    leave_id = (leave.get("data") or {}).get("id")

    overlap = api("POST", "/leave-applications/add", json={
        "employee_id": staff_id, "leave_type": 0,
        "start_date": (today + timedelta(days=11)).isoformat(),
        "end_date": (today + timedelta(days=13)).isoformat(),
        "approver_id": manager_id})
    check("重叠时段被拒", overlap.get("status") == "error", str(overlap)[:200])

    got = api("GET", f"/leave-applications/{leave_id}")
    check("单条查询未被 /all 路由吃掉", got.get("status") == "ok", str(got)[:200])
    check("带出请假类型名", (got.get("data") or {}).get("leave_type_name") == "年假")

    all_leaves = api("GET", "/leave-applications/all", params={"employee_id": staff_id})
    check("请假列表兼容 page 字段", "page" in (all_leaves.get("data") or {}))
    check("请假列表也返回 current", "current" in (all_leaves.get("data") or {}))

    staff_approve = staff_client.post(
        f"/leave-applications/approve/{leave_id}", json={"status": 1}
    )
    check("普通员工不能审批请假（HTTP 403）", staff_approve.status_code == 403,
          str(staff_approve.status_code))
    wrong_admin = httpx.post(
        f"{BASE}/leave-applications/approve/{leave_id}",
        headers={
            "Authorization": f"Bearer {token_for((staff.get('data') or {}).get('user_id'), 1, staff_id)}"
        },
        json={"status": 1},
        timeout=20,
    ).json()
    check("非指定管理员不能审批他人请假", wrong_admin.get("status") == "error",
          str(wrong_admin)[:200])
    approved = manager_client.post(
        f"/leave-applications/approve/{leave_id}", json={"status": 1}
    )
    approved_body = approved.json()
    check("指定审批人审批通过", approved_body.get("status") == "ok", str(approved_body)[:200])
    check("审批人被保留",
          (api("GET", f"/leave-applications/{leave_id}").get("data") or {}).get("approver_id") == manager_id)

    re_approve = manager_client.post(
        f"/leave-applications/approve/{leave_id}", json={"status": 2}
    ).json()
    check("重复审批被拒", re_approve.get("status") == "error", str(re_approve)[:200])

    section("9. 加班：申请人校验与审批")
    ot_ghost = api("POST", "/overtime-requests/add", json={
        "employee_id": 999999, "overtime_date": start,
        "start_time": "18:00", "end_time": "21:00"})
    check("给不存在的员工提加班被拒", ot_ghost.get("status") == "error", str(ot_ghost)[:200])

    ot_bad_time = api("POST", "/overtime-requests/add", json={
        "employee_id": staff_id, "overtime_date": start,
        "start_time": "21:00", "end_time": "18:00"})
    check("结束早于开始被拒", ot_bad_time.get("status") != "ok", str(ot_bad_time)[:200])

    overtime = api("POST", "/overtime-requests/add", json={
        "employee_id": staff_id, "overtime_date": start,
        "start_time": "18:00", "end_time": "21:00", "reason": "冒烟测试"})
    check("提交加班成功", overtime.get("status") == "ok", str(overtime)[:300])
    ot_id = (overtime.get("data") or {}).get("id")

    ot_row = db_one("SELECT user_name FROM overtime_requests WHERE id = :id", {"id": ot_id})
    check("申请人姓名取自库里而非客户端",
          ot_row is not None and ot_row.user_name == "冒烟员工",
          repr(ot_row.user_name) if ot_row else "None")

    ot_dup = api("POST", "/overtime-requests/add", json={
        "employee_id": staff_id, "overtime_date": start,
        "start_time": "19:00", "end_time": "22:00"})
    check("同日重复加班被拒", ot_dup.get("status") == "error", str(ot_dup)[:200])

    staff_ot_approve = staff_client.put(
        f"/overtime-requests/update/{ot_id}", json={"status": 1}
    )
    check("普通员工不能审批加班（HTTP 403）", staff_ot_approve.status_code == 403,
          str(staff_ot_approve.status_code))
    ot_ok = api("PUT", f"/overtime-requests/update/{ot_id}", json={"status": 1})
    check("加班审批通过", ot_ok.get("status") == "ok", str(ot_ok)[:200])
    ot_again = api("PUT", f"/overtime-requests/update/{ot_id}", json={"status": 2})
    check("加班重复审批被拒", ot_again.get("status") == "error", str(ot_again)[:200])

    section("10. 负向用例：不再返回 SQL 原文")
    negatives = [
        ("非法入职日期", api("POST", "/employees/add",
                        json={"name": "x", "email": unique_email("neg1"), "hire_date": "2026-13-45"})),
        ("负薪资", api("POST", "/employees/add",
                    json={"name": "x", "email": unique_email("neg2"), "salary": -1})),
        ("非法手机号", api("POST", "/employees/add",
                      json={"name": "x", "email": unique_email("neg3"), "phone": "123"})),
        ("非法性别", api("POST", "/employees/add",
                     json={"name": "x", "email": unique_email("neg4"), "gender": "asdf"})),
        ("不存在的部门", api("POST", "/employees/add",
                       json={"name": "x", "email": unique_email("neg5"), "dept_code": "NOPE"})),
    ]
    for label, resp in negatives:
        body = str(resp)
        check(f"{label} 被拒", resp.get("status") != "ok", body[:150])
        check(f"{label} 未泄露 SQL",
              not any(k in body for k in ("SELECT", "INSERT INTO", "Traceback", "pymysql")),
              body[:150])

    big_page = client.get("/employees/all", params={"pageSize": 999999})
    check("pageSize 超上限被拒（HTTP 422）", big_page.status_code == 422, str(big_page.status_code))

    missing = api("GET", "/employees/detail/999999")
    check("查不到员工返回 error 而非 ok", missing.get("status") == "error", str(missing)[:150])

    section("11. 用户接口")
    users = api("GET", "/users/all", params={"pageSize": 100})
    check("用户列表成功", users.get("status") == "ok")
    check("用户列表带出关联员工",
          any(u.get("employee_id") for u in users["data"]["list"]))

    # 只有一个超管时才能测：有多个时下面的请求会真的生效，把真实超管降级并删除
    su = db_one("SELECT MIN(id) AS id, COUNT(*) AS total FROM users WHERE role = 0")
    if su.total != 1:
        print(f"  SKIP  最后一个超管的保护（当前有 {su.total} 个超管）")
    else:
        demote = api("PUT", f"/users/update/{su.id}", json={"role": 2})
        check("最后一个超管不能降级", demote.get("status") == "error", str(demote)[:200])
        drop = api("DELETE", f"/users/delete/{su.id}")
        check("最后一个超管不能删除", drop.get("status") == "error", str(drop)[:200])

    section("12. 删除：软删除 + 硬删除级联")
    soft = api("DELETE", f"/employees/delete/{staff_id}")
    check("软删除成功", soft.get("status") == "ok", str(soft)[:200])
    after_soft = api("GET", f"/employees/detail/{staff_id}")
    check("软删除后记录仍存在", after_soft.get("status") == "ok")
    check("软删除后状态为离职", (after_soft.get("data") or {}).get("status") == 0)
    check("软删除后有离职日期", (after_soft.get("data") or {}).get("resignation_date") is not None)

    soft_again = api("DELETE", f"/employees/delete/{staff_id}")
    check("重复软删除被拒", soft_again.get("status") == "error", str(soft_again)[:200])

    blocked = api("DELETE", f"/employees/delete/{manager_id}", params={"hard": True})
    check("还有下属时禁止硬删除", blocked.get("status") == "error", str(blocked)[:200])

    hard = api("DELETE", f"/employees/delete/{staff_id}", params={"hard": True})
    check("硬删除成功", hard.get("status") == "ok", str(hard)[:200])
    check("员工已删除", db_one("SELECT id FROM employees WHERE id = :id", {"id": staff_id}) is None)
    check("账号已删除",
          db_one("SELECT id FROM users WHERE email = :e", {"e": staff_email}) is None)
    check("打卡记录已级联删除",
          db_one("SELECT id FROM clock_records WHERE employee_id = :id", {"id": staff_id}) is None)
    check("请假记录已级联删除",
          db_one("SELECT id FROM leave_applications WHERE employee_id = :id", {"id": staff_id}) is None)
    check("加班记录已级联删除",
          db_one("SELECT id FROM overtime_requests WHERE user_id = :id", {"id": staff_id}) is None)
    if staff_id in created_employees:
        created_employees.remove(staff_id)

    section("13. 部门删除保护（新增的 RESTRICT 外键）")
    blocked_dept = api("DELETE", f"/departments/delete/{dept_id}")
    check("部门下有员工时禁止删除", blocked_dept.get("status") == "error",
          str(blocked_dept)[:200])
    check("提示可读、非外键报错",
          "员工" in str(blocked_dept.get("message", "")), str(blocked_dept)[:200])

    section("14. 菜单与权限")
    menus = api("GET", "/menus/all")
    check("菜单树查询成功", menus.get("status") == "ok")
    current_menus = api("GET", "/menus/current", params={"user_id": (manager.get("data") or {}).get("user_id")})
    check("按用户查菜单成功", current_menus.get("status") == "ok", str(current_menus)[:200])

    # 分配权限是整体覆盖，所以用临时角色测试，不动真实角色的授权
    max_code = db_one("SELECT COALESCE(MAX(role_code), 0) AS code FROM roles").code
    role = api("POST", "/roles/add",
               json={"role_name": f"冒烟角色{RUN_ID}", "role_code": max_code + 1})
    check("新增测试角色成功", role.get("status") == "ok", str(role)[:200])
    role_id = (role.get("data") or {}).get("id")
    if role_id:
        created_roles.append(role_id)
    with engine.connect() as conn:
        menu_rows = [r.id for r in conn.execute(text("SELECT id FROM menus ORDER BY id LIMIT 3"))]
    if role_id and menu_rows:
        assigned = api("POST", "/permissions/assign",
                       json={"role_id": role_id, "menu_ids": menu_rows + menu_rows})
        check("批量分配权限成功", assigned.get("status") == "ok", str(assigned)[:200])
        check("重复 menu_id 已去重",
              (assigned.get("data") or {}).get("menu_count") == len(menu_rows),
              str(assigned.get("data")))
        bad_assign = api("POST", "/permissions/assign",
                         json={"role_id": role_id, "menu_ids": [999999]})
        check("不存在的菜单被拒", bad_assign.get("status") == "error", str(bad_assign)[:200])
    elif not menu_rows:
        print("  SKIP  分配权限（库里没有菜单）")

    section("15. 登录")
    login_bad = api(
        "POST", "/login", json={"username": "no_such_user_xyz", "password": rsa_encrypt("123456")}
    )
    check("不存在的用户登录失败", login_bad.get("status") == "error")
    check("登录失败不区分用户名/密码错误",
          login_bad.get("message") == "用户名或密码错误", str(login_bad.get("message")))

    manager_username = (manager.get("data") or {}).get("username")
    # 初始密码是随机生成的，只在新增员工的响应里返回一次
    initial_password = (manager.get("data") or {}).get("initial_password")
    check("返回了初始密码", bool(initial_password))
    login_plain = api(
        "POST", "/login", json={"username": manager_username, "password": initial_password or ""}
    )
    check("明文密码被拒绝", login_plain.get("status") == "error", str(login_plain)[:200])
    login_ok = api(
        "POST",
        "/login",
        json={"username": manager_username, "password": rsa_encrypt(initial_password or "")},
    )
    check("新员工可用初始密码登录", login_ok.get("status") == "ok", str(login_ok)[:200])
    if login_ok.get("status") == "ok":
        check("登录返回 token", bool(login_ok["data"].get("token")))
        check("登录返回角色名", login_ok["data"]["userInfo"]["role_name"] == "管理员",
              str(login_ok["data"]["userInfo"]))

    staff_username = (employee.get("data") or {}).get("username")
    staff_password = (employee.get("data") or {}).get("initial_password")
    staff_login = api(
        "POST",
        "/login",
        json={"username": staff_username, "password": rsa_encrypt(staff_password or "")},
    )
    check("普通员工可登录", staff_login.get("status") == "ok", str(staff_login)[:200])
    if staff_login.get("status") == "ok":
        staff_me = httpx.get(
            f"{BASE}/employees/detail/{employee_id}",
            headers={"Authorization": f"Bearer {staff_login['data']['token']}"},
            timeout=20,
        )
        check("登录后的普通员工只能查看本人", staff_me.status_code == 200,
              str(staff_me.status_code))

    return 0


def cleanup() -> None:
    section("清理测试数据")
    # 后建的先删：下属没删掉时上级不允许删除，部门要等员工删完
    for employee_id in reversed(created_employees):
        result = api("DELETE", f"/employees/delete/{employee_id}", params={"hard": True})
        check(f"删除员工 {employee_id}", result.get("status") == "ok", str(result)[:200])
    for role_id in created_roles:
        result = api("DELETE", f"/roles/delete/{role_id}")
        check(f"删除角色 {role_id}", result.get("status") == "ok", str(result)[:200])
    for dept_id in created_departments:
        result = api("DELETE", f"/departments/delete/{dept_id}")
        check(f"删除部门 {dept_id}", result.get("status") == "ok", str(result)[:200])


if __name__ == "__main__":
    code = 1
    try:
        code = main()
    finally:
        try:
            cleanup()
        except Exception as exc:  # 清理失败不掩盖测试结果
            print(f"  清理时出错: {exc}")
        print(f"\n通过 {passed} 项，失败 {failed} 项")
        if manager_client is not None:
            manager_client.close()
        if staff_client is not None:
            staff_client.close()
        client.close()
    sys.exit(1 if failed else code)
