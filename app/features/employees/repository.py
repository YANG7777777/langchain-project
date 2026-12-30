"""employees 表的数据访问。只执行 SQL，不提交事务。"""

from datetime import date
from typing import Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.features.employees.schemas import SORTABLE_FIELDS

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


# ---------------------------------------------------------------- 查询


def get_detail(db: Session, employee_id: int):
    """员工 + 部门/账号/角色/上级信息，用于接口返回。"""
    return db.execute(
        text(f"SELECT {EMPLOYEE_COLUMNS} {EMPLOYEE_JOINS} WHERE e.id = :id LIMIT 1"),
        {"id": employee_id},
    ).fetchone()


def get_basic(db: Session, employee_id: int):
    """只取校验要用的字段，供打卡/请假/加班等其他域判断员工是否存在、在职。"""
    return db.execute(
        text(
            """
            SELECT e.id, e.name, e.user_id, e.status, u.role AS role_code
            FROM employees e
            LEFT JOIN users u ON u.id = e.user_id
            WHERE e.id = :id
            LIMIT 1
            """
        ),
        {"id": employee_id},
    ).fetchone()


def get_by_user_id(db: Session, user_id: int):
    return db.execute(
        text("SELECT id, name, status FROM employees WHERE user_id = :user_id LIMIT 1"),
        {"user_id": user_id},
    ).fetchone()


def get_approver_id(db: Session, employee_id: int) -> Optional[int]:
    record = db.execute(
        text("SELECT approver_id FROM employees WHERE id = :id LIMIT 1"), {"id": employee_id}
    ).fetchone()
    return record.approver_id if record else None


def search(
    db: Session,
    *,
    employee_id: Optional[int],
    user_id: Optional[int],
    name: Optional[str],
    dept_code: Optional[str],
    status: Optional[int],
    position: Optional[str],
    hire_date_start: Optional[date],
    hire_date_end: Optional[date],
    sort_by: str,
    sort_order: str,
    limit: int,
    offset: int,
):
    # 这两项会拼进 SQL，调用方虽已校验，这里再兜底一次
    if sort_by not in SORTABLE_FIELDS or sort_order.upper() not in ("ASC", "DESC"):
        raise RuntimeError(f"非法的排序参数: {sort_by} {sort_order}")

    where_clauses = []
    params: dict = {}

    if employee_id is not None:
        where_clauses.append("e.id = :id")
        params["id"] = employee_id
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
        params["hire_date_start"] = hire_date_start
    if hire_date_end:
        where_clauses.append("e.hire_date <= :hire_date_end")
        params["hire_date_end"] = hire_date_end

    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    total = db.execute(
        text(f"SELECT COUNT(*) as total {EMPLOYEE_JOINS} {where_sql}"), params
    ).fetchone().total

    rows = db.execute(
        text(
            f"SELECT {EMPLOYEE_COLUMNS} {EMPLOYEE_JOINS} {where_sql} "
            f"ORDER BY e.{sort_by} {sort_order.upper()}, e.id ASC LIMIT :limit OFFSET :offset"
        ),
        {**params, "limit": limit, "offset": offset},
    ).fetchall()
    return rows, total


def list_by_roles(db: Session, role_a: int, role_b: int):
    return db.execute(
        text(
            f"SELECT {EMPLOYEE_COLUMNS} {EMPLOYEE_JOINS} "
            "WHERE u.role IN (:role_a, :role_b) ORDER BY e.id DESC"
        ),
        {"role_a": role_a, "role_b": role_b},
    ).fetchall()


def email_taken(db: Session, email: str, exclude_id: Optional[int] = None) -> bool:
    exclude_sql = " AND id != :id" if exclude_id is not None else ""
    row = db.execute(
        text(f"SELECT id FROM employees WHERE email = :email{exclude_sql} LIMIT 1"),
        {"email": email, **({"id": exclude_id} if exclude_id is not None else {})},
    ).fetchone()
    return row is not None


def count_subordinates(db: Session, employee_id: int) -> int:
    return db.execute(
        text("SELECT COUNT(*) as count FROM employees WHERE approver_id = :id"),
        {"id": employee_id},
    ).fetchone().count


def count_by_dept_code(db: Session, dept_code: str) -> int:
    return db.execute(
        text("SELECT COUNT(*) as count FROM employees WHERE dept_code = :code"),
        {"code": dept_code},
    ).fetchone().count


# ---------------------------------------------------------------- 写入


def insert(db: Session, values: dict) -> int:
    result = db.execute(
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
        values,
    )
    return result.lastrowid


def link_user(db: Session, employee_id: int, user_id: int) -> None:
    db.execute(
        text("UPDATE employees SET user_id = :user_id WHERE id = :id"),
        {"user_id": user_id, "id": employee_id},
    )


def update(
    db: Session, employee_id: int, updates: dict, *, fill_resignation_date: bool = False
) -> None:
    """按字段更新。fill_resignation_date 为 True 时，离职日期为空则补成今天。"""
    set_parts = [f"{field} = :{field}" for field in updates]
    if fill_resignation_date:
        set_parts.append("resignation_date = COALESCE(resignation_date, CURDATE())")
    db.execute(
        text(f"UPDATE employees SET {', '.join(set_parts)}, updated_at = NOW() WHERE id = :id"),
        {**updates, "id": employee_id},
    )


def update_email_by_user_id(db: Session, user_id: int, email: str) -> None:
    db.execute(
        text("UPDATE employees SET email = :email, updated_at = NOW() WHERE user_id = :id"),
        {"email": email, "id": user_id},
    )


def sync_department_name(db: Session, dept_id: int) -> None:
    """部门改名后，同步员工档案里冗余的 department_name。"""
    db.execute(
        text(
            """
            UPDATE employees e
            JOIN departments d ON d.dept_code = e.dept_code
            SET e.department_name = d.dept_name, e.updated_at = NOW()
            WHERE d.id = :id
            """
        ),
        {"id": dept_id},
    )


def delete(db: Session, employee_id: int) -> None:
    # 打卡/请假/加班记录由外键 ON DELETE CASCADE 级联清理
    db.execute(text("DELETE FROM employees WHERE id = :id"), {"id": employee_id})
