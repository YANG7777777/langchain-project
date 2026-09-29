from typing import Optional

import bcrypt
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.constants import (
    EMPLOYEE_RESIGNED,
    EMPLOYEE_STATUS_MAP,
    PAGE_SIZE_DEFAULT,
    PAGE_SIZE_MAX,
    ROLE_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    get_role_name,
)
from app.dependencies.database import get_db
from app.schemas.employee import (
    NULLABLE_FIELDS,
    EmployeeAddRequest,
    EmployeeUpdateRequest,
)
from app.utils.password import generate_initial_password, truncate_for_bcrypt
from app.utils.response import fail, fail_internal, ok, page
from app.utils.username import build_unique_username
from app.utils.validators import parse_date_strict

router = APIRouter(tags=["Employees"])

# 列表与详情共用同一份字段，避免两边字段对不上（原先详情缺 approver/role 信息）
EMPLOYEE_COLUMNS = """
    e.id, e.user_id, e.name, e.gender,
    DATE_FORMAT(e.birthday, '%Y-%m-%d') as birthday,
    e.phone, e.email, e.dept_code,
    COALESCE(d.dept_name, e.department_name) as department_name,
    e.position,
    DATE_FORMAT(e.hire_date, '%Y-%m-%d') as hire_date,
    DATE_FORMAT(e.confirmation_date, '%Y-%m-%d') as confirmation_date,
    DATE_FORMAT(e.resignation_date, '%Y-%m-%d') as resignation_date,
    e.status, e.salary, e.education,
    e.approver_id, approver.name as approver_name,
    u.username, u.role as role_code, r.id as role_id, r.role_name,
    e.creator_id, e.updater_id,
    DATE_FORMAT(e.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(e.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""

# 员工与账号统一通过 e.user_id 关联；角色通过 users.role = roles.role_code 关联。
# 原先 /employees/all 按 email 关联、/employees/admins 按 id 关联，
# 且 admins 里错写成 u.role = r.role_id（该列全是 NULL，角色名恒为空）。
EMPLOYEE_JOINS = """
    FROM employees e
    LEFT JOIN departments d ON d.dept_code = e.dept_code
    LEFT JOIN users u ON u.id = e.user_id
    LEFT JOIN roles r ON r.role_code = u.role
    LEFT JOIN employees approver ON approver.id = e.approver_id
"""

SORTABLE_COLUMNS = {
    "id": "e.id",
    "name": "e.name",
    "hire_date": "e.hire_date",
    "salary": "e.salary",
    "status": "e.status",
    "created_at": "e.created_at",
}


def _row_to_employee(record) -> dict:
    return {
        "id": record.id,
        "user_id": record.user_id,
        "name": record.name,
        "gender": record.gender,
        "birthday": record.birthday,
        "phone": record.phone,
        "email": record.email,
        "dept_code": record.dept_code,
        "department_name": record.department_name,
        "position": record.position,
        "hire_date": record.hire_date,
        "confirmation_date": record.confirmation_date,
        "resignation_date": record.resignation_date,
        "status": record.status,
        "status_name": EMPLOYEE_STATUS_MAP.get(record.status, "未知"),
        "salary": record.salary,
        "education": record.education,
        "approver_id": record.approver_id,
        "approver_name": record.approver_name,
        "username": record.username,
        "role_id": record.role_id,
        "role_code": record.role_code,
        "role_name": record.role_name or get_role_name(record.role_code),
        "creator_id": record.creator_id,
        "updater_id": record.updater_id,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _resolve_department(db: Session, dept_code: Optional[str]) -> Optional[str]:
    """校验部门编码并返回部门名。编码不存在时抛业务错误而不是静默写 NULL。"""
    if not dept_code:
        return None
    record = db.execute(
        text("SELECT dept_name FROM departments WHERE dept_code = :dept_code LIMIT 1"),
        {"dept_code": dept_code},
    ).fetchone()
    if record is None:
        raise ValueError(f"部门编码 {dept_code} 不存在")
    return record.dept_name


def _validate_approver(db: Session, approver_id: Optional[int], employee_id: Optional[int]) -> None:
    """校验上级领导人：必须存在、不能是自己、不能形成环。"""
    if approver_id is None:
        return
    if employee_id is not None and approver_id == employee_id:
        raise ValueError("上级领导人不能是本人")

    record = db.execute(
        text("SELECT id FROM employees WHERE id = :id LIMIT 1"), {"id": approver_id}
    ).fetchone()
    if record is None:
        raise ValueError(f"上级领导人（员工ID {approver_id}）不存在")

    if employee_id is None:
        return

    # 沿审批链向上走，若回到自己说明成环（A 的上级是 B、B 的上级是 A）
    seen = {employee_id}
    cursor = approver_id
    while cursor is not None:
        if cursor in seen:
            raise ValueError("上级领导人设置会形成循环上报关系")
        seen.add(cursor)
        parent = db.execute(
            text("SELECT approver_id FROM employees WHERE id = :id LIMIT 1"), {"id": cursor}
        ).fetchone()
        cursor = parent.approver_id if parent else None


def _validate_role_code(db: Session, role_code: Optional[int]) -> None:
    if role_code is None:
        return
    record = db.execute(
        text("SELECT id FROM roles WHERE role_code = :role_code LIMIT 1"), {"role_code": role_code}
    ).fetchone()
    if record is None:
        raise ValueError(f"角色 {role_code} 在角色表中不存在")


def _fetch_employee(db: Session, employee_id: int) -> Optional[dict]:
    record = db.execute(
        text(f"SELECT {EMPLOYEE_COLUMNS} {EMPLOYEE_JOINS} WHERE e.id = :id LIMIT 1"),
        {"id": employee_id},
    ).fetchone()
    return _row_to_employee(record) if record else None


# 获取所有员工（分页 + 按姓名/部门/在职状态/职位/入职日期筛选）
@router.get("/employees/all")
async def employees_all(
    id: Optional[int] = None,
    user_id: Optional[int] = Query(None, ge=1, description="关联账号 ID（users.id）"),
    name: Optional[str] = None,
    dept_code: Optional[str] = None,
    status: Optional[int] = Query(None, ge=0, le=1),
    position: Optional[str] = None,
    hire_date_start: Optional[str] = Query(None, description="入职日期起，YYYY-MM-DD"),
    hire_date_end: Optional[str] = Query(None, description="入职日期止，YYYY-MM-DD"),
    page_: int = Query(1, ge=1, alias="page", description="页码"),
    current: Optional[int] = Query(None, ge=1, description="页码（与 page 等价）"),
    pageSize: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=PAGE_SIZE_MAX, description="每页条数"),
    sortBy: str = Query("id", description=f"排序字段: {'/'.join(SORTABLE_COLUMNS)}"),
    sortOrder: str = Query("asc", pattern="^(asc|desc|ASC|DESC)$"),
    db: Session = Depends(get_db),
):
    try:
        if sortBy not in SORTABLE_COLUMNS:
            return fail(f"排序字段只能是 {'/'.join(SORTABLE_COLUMNS)} 之一")

        current_page = current or page_
        where_clauses = []
        params: dict = {}

        if id is not None:
            where_clauses.append("e.id = :id")
            params["id"] = id
        if user_id is not None:
            where_clauses.append("e.user_id = :user_id")
            params["user_id"] = user_id
        if name:
            where_clauses.append("e.name LIKE :name")
            params["name"] = f"%{name}%"
        if dept_code:
            where_clauses.append("e.dept_code = :dept_code")
            params["dept_code"] = dept_code
        if status is not None:
            where_clauses.append("e.status = :status")
            params["status"] = status
        if position:
            where_clauses.append("e.position LIKE :position")
            params["position"] = f"%{position}%"
        if hire_date_start:
            where_clauses.append("e.hire_date >= :hire_date_start")
            params["hire_date_start"] = parse_date_strict(hire_date_start, "hire_date_start")
        if hire_date_end:
            where_clauses.append("e.hire_date <= :hire_date_end")
            params["hire_date_end"] = parse_date_strict(hire_date_end, "hire_date_end")

        where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        total = db.execute(
            text(f"SELECT COUNT(*) as total {EMPLOYEE_JOINS} {where_sql}"), params
        ).fetchone().total

        # sortBy 走白名单、sortOrder 走正则，不存在拼接注入
        order_sql = f"ORDER BY {SORTABLE_COLUMNS[sortBy]} {sortOrder.upper()}, e.id ASC"
        params["limit"] = pageSize
        params["offset"] = (current_page - 1) * pageSize

        records = db.execute(
            text(
                f"SELECT {EMPLOYEE_COLUMNS} {EMPLOYEE_JOINS} {where_sql} "
                f"{order_sql} LIMIT :limit OFFSET :offset"
            ),
            params,
        ).fetchall()

        return page(
            [_row_to_employee(r) for r in records],
            total,
            current_page,
            pageSize,
            "查询员工列表成功",
        )

    except ValueError as e:
        return fail(str(e))
    except SQLAlchemyError as e:
        return fail_internal(e, "查询员工列表")
    except Exception as e:
        return fail_internal(e, "查询员工列表")


# 获取员工详情
@router.get("/employees/detail/{id}")
async def employees_detail(id: int, db: Session = Depends(get_db)):
    try:
        employee = _fetch_employee(db, id)
        if employee is None:
            return fail("员工不存在")
        return ok(employee, "查询员工详情成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询员工详情")
    except Exception as e:
        return fail_internal(e, "查询员工详情")


# 获取所有管理员（含超管）
@router.get("/employees/admins")
async def get_all_admins(db: Session = Depends(get_db)):
    try:
        records = db.execute(
            text(
                f"SELECT {EMPLOYEE_COLUMNS} {EMPLOYEE_JOINS} "
                "WHERE u.role IN (:super_admin, :admin) ORDER BY e.id DESC"
            ),
            {"super_admin": ROLE_SUPER_ADMIN, "admin": ROLE_ADMIN},
        ).fetchall()
        return ok([_row_to_employee(r) for r in records], "查询管理员列表成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询管理员列表")
    except Exception as e:
        return fail_internal(e, "查询管理员列表")


# 新增员工（同时开通登录账号，整个过程在一个事务里）
@router.post("/employees/add")
async def employees_add(
    request: EmployeeAddRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        role_code = request.resolved_role_code()
        if role_code is None:
            role_code = ROLE_EMPLOYEE

        department_name = _resolve_department(db, request.dept_code)
        _validate_approver(db, request.approver_id, None)
        _validate_role_code(db, role_code)

        for table, label in (("users", "登录账号"), ("employees", "员工")):
            exists = db.execute(
                text(f"SELECT id FROM {table} WHERE email = :email LIMIT 1"),
                {"email": request.email},
            ).fetchone()
            if exists:
                return fail(f"邮箱 {request.email} 已被其他{label}使用")

        # 员工与账号必须一起成功或一起失败：原先分两次 commit，不传邮箱时会
        # 留下「员工已入库、账号创建失败」的半条数据
        employee_result = db.execute(
            text(
                """
                INSERT INTO employees
                    (name, gender, birthday, phone, email, dept_code, department_name, position,
                     hire_date, confirmation_date, resignation_date, status, salary, education,
                     approver_id, creator_id, updater_id, created_at, updated_at)
                VALUES
                    (:name, :gender, :birthday, :phone, :email, :dept_code, :department_name, :position,
                     :hire_date, :confirmation_date, :resignation_date, :status, :salary, :education,
                     :approver_id, :creator_id, :updater_id, NOW(), NOW())
                """
            ),
            {
                "name": request.name,
                "gender": request.gender,
                "birthday": parse_date_strict(request.birthday, "birthday"),
                "phone": request.phone,
                "email": request.email,
                "dept_code": request.dept_code,
                "department_name": department_name,
                "position": request.position,
                "hire_date": parse_date_strict(request.hire_date, "hire_date"),
                "confirmation_date": parse_date_strict(request.confirmation_date, "confirmation_date"),
                "resignation_date": parse_date_strict(request.resignation_date, "resignation_date"),
                "status": request.status,
                "salary": request.salary,
                "education": request.education,
                "approver_id": request.approver_id,
                "creator_id": creator_id,
                # 原先写的是 creator_id + 1，凭空 +1 没有任何依据
                "updater_id": creator_id,
            },
        )
        employee_id = employee_result.lastrowid

        def username_taken(candidate: str) -> bool:
            return (
                db.execute(
                    text("SELECT id FROM users WHERE username = :username LIMIT 1"),
                    {"username": candidate},
                ).fetchone()
                is not None
            )

        # 重名时加数字后缀，而不是像原先那样跳过建账号却谎报账号已创建
        username = build_unique_username(request.name, employee_id, username_taken)
        initial_password = generate_initial_password()
        password_hash = bcrypt.hashpw(
            truncate_for_bcrypt(initial_password), bcrypt.gensalt()
        ).decode("utf-8")

        user_result = db.execute(
            text(
                """
                INSERT INTO users (username, password, email, role, created_at, updated_at)
                VALUES (:username, :password, :email, :role, NOW(), NOW())
                """
            ),
            {
                "username": username,
                "password": password_hash,
                "email": request.email,
                "role": role_code,
            },
        )
        user_id = user_result.lastrowid

        db.execute(
            text("UPDATE employees SET user_id = :user_id WHERE id = :id"),
            {"user_id": user_id, "id": employee_id},
        )
        db.commit()

        created = _fetch_employee(db, employee_id) or {}
        # 仅创建时一次性返回，请前端提示用户妥善保存并尽快改密
        created["initial_password"] = initial_password
        return ok(created, "新增员工成功，已同时开通登录账号")

    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "新增员工")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "新增员工")


# 修改员工
@router.put("/employees/update/{id}")
async def employees_update(
    id: int,
    request: EmployeeUpdateRequest,
    updater_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        existing = db.execute(
            text("SELECT id, user_id, email FROM employees WHERE id = :id LIMIT 1"), {"id": id}
        ).fetchone()
        if existing is None:
            return fail("员工不存在")

        # 只处理请求里显式出现的字段，从而支持把 approver_id 这类字段传 null 清空
        changed = request.changed_fields()
        role_code = changed.pop("role_code", None)
        legacy_role_id = changed.pop("role_id", None)

        if role_code is None and legacy_role_id is not None:
            role_record = db.execute(
                text("SELECT role_code FROM roles WHERE id = :role_id LIMIT 1"),
                {"role_id": legacy_role_id},
            ).fetchone()
            if role_record is None:
                return fail(f"角色（roles.id={legacy_role_id}）不存在")
            role_code = role_record.role_code

        if "dept_code" in changed:
            changed["department_name"] = _resolve_department(db, changed["dept_code"])
        if "approver_id" in changed:
            _validate_approver(db, changed["approver_id"], id)
        if "email" in changed and changed["email"]:
            conflict = db.execute(
                text(
                    "SELECT e.id FROM employees e WHERE e.email = :email AND e.id != :id LIMIT 1"
                ),
                {"email": changed["email"], "id": id},
            ).fetchone()
            if conflict:
                return fail(f"邮箱 {changed['email']} 已被其他员工使用")
            if existing.user_id is not None:
                user_conflict = db.execute(
                    text(
                        "SELECT id FROM users WHERE email = :email AND id != :user_id LIMIT 1"
                    ),
                    {"email": changed["email"], "user_id": existing.user_id},
                ).fetchone()
                if user_conflict:
                    return fail(f"邮箱 {changed['email']} 已被其他登录账号使用")
        _validate_role_code(db, role_code)

        for field in ("birthday", "hire_date", "confirmation_date", "resignation_date"):
            if field in changed:
                changed[field] = parse_date_strict(changed[field], field)

        # 非空字段不接受被清空
        for field, value in list(changed.items()):
            if value is None and field not in NULLABLE_FIELDS:
                return fail(f"{field} 不能置空")

        if not changed and role_code is None:
            return fail("没有需要更新的字段")

        if changed:
            # 转离职时自动补离职日期；恢复在职不强制清空（保留历史）
            auto_resignation_date = (
                changed.get("status") == EMPLOYEE_RESIGNED
                and "resignation_date" not in changed
            )
            changed["updater_id"] = updater_id
            set_parts = [f"{field} = :{field}" for field in changed]
            if auto_resignation_date:
                set_parts.append("resignation_date = COALESCE(resignation_date, CURDATE())")
            set_sql = ", ".join(set_parts)
            db.execute(
                text(f"UPDATE employees SET {set_sql}, updated_at = NOW() WHERE id = :id"),
                {**changed, "id": id},
            )

        # 员工邮箱变更时同步登录账号，避免两张表长期漂移
        if "email" in changed and changed["email"] and existing.user_id is not None:
            db.execute(
                text(
                    "UPDATE users SET email = :email, updated_at = NOW() WHERE id = :user_id"
                ),
                {"email": changed["email"], "user_id": existing.user_id},
            )

        # 角色落在账号上，通过 user_id 定位（原先按 email 更新，员工没邮箱就静默失效）
        if role_code is not None:
            if existing.user_id is None:
                return fail("该员工没有关联的登录账号，无法修改角色")
            db.execute(
                text("UPDATE users SET role = :role, updated_at = NOW() WHERE id = :user_id"),
                {"role": role_code, "user_id": existing.user_id},
            )

        db.commit()

        # 返回库里的真实值，而不是回显请求体
        return ok(_fetch_employee(db, id), "修改员工成功")

    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "修改员工")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "修改员工")


# 删除员工：默认软删除（转为离职），hard=true 才物理删除
@router.delete("/employees/delete/{id}")
async def employees_delete(
    id: int,
    hard: bool = Query(False, description="true 时物理删除，并级联清理打卡/请假/加班记录"),
    db: Session = Depends(get_db),
):
    try:
        existing = db.execute(
            text("SELECT id, name, user_id, status FROM employees WHERE id = :id LIMIT 1"),
            {"id": id},
        ).fetchone()
        if existing is None:
            return fail("员工不存在")

        subordinates = db.execute(
            text("SELECT COUNT(*) as count FROM employees WHERE approver_id = :id"), {"id": id}
        ).fetchone().count

        if not hard:
            if existing.status == EMPLOYEE_RESIGNED:
                return fail("该员工已是离职状态")
            db.execute(
                text(
                    """
                    UPDATE employees
                    SET status = :status,
                        resignation_date = COALESCE(resignation_date, CURDATE()),
                        updated_at = NOW()
                    WHERE id = :id
                    """
                ),
                {"status": EMPLOYEE_RESIGNED, "id": id},
            )
            db.commit()
            message = "员工已转为离职状态，关联登录账号将无法登录"
            if subordinates:
                message += f"（仍是 {subordinates} 名员工的上级领导人，请及时改派）"
            return ok({"id": id, "status": EMPLOYEE_RESIGNED, "hard": False}, message)

        # 物理删除前拦住还挂着下属的情况：外键是 SET NULL，直接删会静默清空
        # 别人的上级领导人
        if subordinates:
            return fail(
                f"该员工还是 {subordinates} 名员工的上级领导人，请先改派后再删除"
            )

        # 打卡/请假/加班记录由外键 ON DELETE CASCADE 级联清理
        db.execute(text("DELETE FROM employees WHERE id = :id"), {"id": id})
        if existing.user_id is not None:
            db.execute(text("DELETE FROM users WHERE id = :user_id"), {"user_id": existing.user_id})
        db.commit()

        return ok({"id": id, "hard": True}, "员工及其关联记录已删除")

    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除员工")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除员工")
