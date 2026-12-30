"""员工业务逻辑。"""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.constants import (
    EMPLOYEE_ACTIVE,
    EMPLOYEE_RESIGNED,
    EMPLOYEE_STATUS_MAP,
    ROLE_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_SUPER_ADMIN,
    get_role_name,
)
from app.core.errors import BusinessError
from app.core.security import generate_initial_password, hash_password
from app.core.validators import parse_date_strict
from app.features.departments import repository as department_repo
from app.features.employees import repository as repo
from app.features.employees.schemas import (
    DATE_FIELDS,
    NULLABLE_FIELDS,
    SORTABLE_FIELDS,
    EmployeeAddRequest,
    EmployeeUpdateRequest,
)
from app.features.employees.username import build_unique_username
from app.features.roles import repository as role_repo
from app.features.users import repository as user_repo


def _to_dict(record) -> dict:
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


def _find_employee(db: Session, employee_id: int) -> Optional[dict]:
    record = repo.get_detail(db, employee_id)
    return _to_dict(record) if record else None


# ---------------------------------------------------------------- 供其他域复用


def require_employee(db: Session, employee_id: int, label: str = "员工"):
    """员工必须存在。label 用于文案，例如「审批人」。"""
    record = repo.get_basic(db, employee_id)
    if record is None:
        raise BusinessError(f"{label}不存在")
    return record


def require_active_employee(db: Session, employee_id: int, resigned_suffix: str = ""):
    """员工必须存在且在职。resigned_suffix 接在「已离职」后面，例如「，无法打卡」。"""
    record = require_employee(db, employee_id)
    if record.status != EMPLOYEE_ACTIVE:
        raise BusinessError(f"员工「{record.name}」已离职{resigned_suffix}")
    return record


# ---------------------------------------------------------------- 校验


def _resolve_department(db: Session, dept_code: Optional[str]) -> Optional[str]:
    """校验部门编码并返回部门名。编码不存在时抛业务错误而不是静默写 NULL。"""
    if not dept_code:
        return None
    record = department_repo.get_by_code(db, dept_code)
    if record is None:
        raise BusinessError(f"部门编码 {dept_code} 不存在")
    return record.dept_name


def _validate_approver(
    db: Session, approver_id: Optional[int], employee_id: Optional[int]
) -> None:
    """校验上级领导人：必须存在、不能是自己、不能形成环。"""
    if approver_id is None:
        return
    if employee_id is not None and approver_id == employee_id:
        raise BusinessError("上级领导人不能是本人")
    if repo.get_basic(db, approver_id) is None:
        raise BusinessError(f"上级领导人（员工ID {approver_id}）不存在")
    if employee_id is None:
        return

    # 沿审批链向上走，若回到自己说明成环（A 的上级是 B、B 的上级是 A）
    seen = {employee_id}
    cursor: Optional[int] = approver_id
    while cursor is not None:
        if cursor in seen:
            raise BusinessError("上级领导人设置会形成循环上报关系")
        seen.add(cursor)
        cursor = repo.get_approver_id(db, cursor)


def _validate_role_code(db: Session, role_code: Optional[int]) -> None:
    if role_code is not None and role_repo.get_id_by_code(db, role_code) is None:
        raise BusinessError(f"角色 {role_code} 在角色表中不存在")


# ---------------------------------------------------------------- 接口用例


def list_employees(
    db: Session,
    *,
    employee_id: Optional[int],
    user_id: Optional[int],
    name: Optional[str],
    dept_code: Optional[str],
    status: Optional[int],
    position: Optional[str],
    hire_date_start: Optional[str],
    hire_date_end: Optional[str],
    sort_by: str,
    sort_order: str,
    page: int,
    page_size: int,
) -> Tuple[List[dict], int]:
    if sort_by not in SORTABLE_FIELDS:
        raise BusinessError(f"排序字段只能是 {'/'.join(SORTABLE_FIELDS)} 之一")

    rows, total = repo.search(
        db,
        employee_id=employee_id,
        user_id=user_id,
        name=name,
        dept_code=dept_code,
        status=status,
        position=position,
        hire_date_start=parse_date_strict(hire_date_start, "hire_date_start"),
        hire_date_end=parse_date_strict(hire_date_end, "hire_date_end"),
        sort_by=sort_by,
        sort_order=sort_order,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return [_to_dict(r) for r in rows], total


def get_employee(db: Session, employee_id: int) -> dict:
    employee = _find_employee(db, employee_id)
    if employee is None:
        raise BusinessError("员工不存在")
    return employee


def list_admins(db: Session) -> List[dict]:
    """管理员列表，含超管。"""
    return [_to_dict(r) for r in repo.list_by_roles(db, ROLE_SUPER_ADMIN, ROLE_ADMIN)]


def create_employee(
    db: Session,
    request: EmployeeAddRequest,
    creator_id: Optional[int],
    actor_role: Optional[int] = None,
) -> dict:
    """新增员工并开通登录账号，整个过程在一个事务里。"""
    role_code = request.resolved_role_code()
    if role_code is None:
        role_code = ROLE_EMPLOYEE
    if actor_role == ROLE_ADMIN and role_code != ROLE_EMPLOYEE:
        raise BusinessError("只有超级管理员可以创建管理员或超级管理员账号")

    department_name = _resolve_department(db, request.dept_code)
    _validate_approver(db, request.approver_id, None)
    _validate_role_code(db, role_code)

    if user_repo.email_taken(db, request.email):
        raise BusinessError(f"邮箱 {request.email} 已被其他登录账号使用")
    if repo.email_taken(db, request.email):
        raise BusinessError(f"邮箱 {request.email} 已被其他员工使用")

    # 员工与账号必须一起成功或一起失败：原先分两次 commit，不传邮箱时会
    # 留下「员工已入库、账号创建失败」的半条数据
    employee_id = repo.insert(
        db,
        {
            "name": request.name,
            "gender": request.gender,
            "phone": request.phone,
            "email": request.email,
            "dept_code": request.dept_code,
            "department_name": department_name,
            "position": request.position,
            **{field: parse_date_strict(getattr(request, field), field) for field in DATE_FIELDS},
            "status": request.status,
            "salary": request.salary,
            "education": request.education,
            "approver_id": request.approver_id,
            "creator_id": creator_id,
            "updater_id": creator_id,
        },
    )

    # 重名时加数字后缀，而不是像原先那样跳过建账号却谎报账号已创建
    username = build_unique_username(
        request.name, employee_id, lambda candidate: user_repo.username_taken(db, candidate)
    )
    initial_password = generate_initial_password()
    user_id = user_repo.insert(
        db,
        username=username,
        password_hash=hash_password(initial_password),
        email=request.email,
        role=role_code,
    )
    repo.link_user(db, employee_id, user_id)
    db.commit()

    created = _find_employee(db, employee_id) or {}
    # 仅创建时一次性返回，请前端提示用户妥善保存并尽快改密
    created["initial_password"] = initial_password
    return created


def update_employee(
    db: Session,
    employee_id: int,
    request: EmployeeUpdateRequest,
    updater_id: Optional[int],
    actor_role: Optional[int] = None,
    actor_employee_id: Optional[int] = None,
) -> Optional[dict]:
    existing = repo.get_basic(db, employee_id)
    if existing is None:
        raise BusinessError("员工不存在")
    if actor_role == ROLE_ADMIN and existing.role_code != ROLE_EMPLOYEE:
        raise BusinessError("管理员只能维护普通员工档案")
    if actor_role == ROLE_ADMIN and actor_employee_id == employee_id:
        raise BusinessError("管理员不能修改自己的档案")

    # 只处理请求里显式出现的字段，从而支持把 approver_id 这类字段传 null 清空
    changed = request.changed_fields()
    role_code = changed.pop("role_code", None)
    legacy_role_id = changed.pop("role_id", None)

    if role_code is None and legacy_role_id is not None:
        role = role_repo.get(db, legacy_role_id)
        if role is None:
            raise BusinessError(f"角色（roles.id={legacy_role_id}）不存在")
        role_code = role.role_code

    if "dept_code" in changed:
        changed["department_name"] = _resolve_department(db, changed["dept_code"])
    if "approver_id" in changed:
        _validate_approver(db, changed["approver_id"], employee_id)

    new_email = changed.get("email")
    if new_email:
        if repo.email_taken(db, new_email, exclude_id=employee_id):
            raise BusinessError(f"邮箱 {new_email} 已被其他员工使用")
        if existing.user_id is not None and user_repo.email_taken(
            db, new_email, exclude_id=existing.user_id
        ):
            raise BusinessError(f"邮箱 {new_email} 已被其他登录账号使用")
    _validate_role_code(db, role_code)
    if actor_role == ROLE_ADMIN and role_code is not None and role_code != ROLE_EMPLOYEE:
        raise BusinessError("只有超级管理员可以分配管理员或超级管理员角色")

    for field in DATE_FIELDS:
        if field in changed:
            changed[field] = parse_date_strict(changed[field], field)

    # 非空字段不接受被清空
    for field, value in changed.items():
        if value is None and field not in NULLABLE_FIELDS:
            raise BusinessError(f"{field} 不能置空")

    if not changed and role_code is None:
        raise BusinessError("没有需要更新的字段")
    if role_code is not None and existing.user_id is None:
        raise BusinessError("该员工没有关联的登录账号，无法修改角色")

    if changed:
        # 转离职时自动补离职日期；恢复在职不强制清空（保留历史）
        fill_resignation_date = (
            changed.get("status") == EMPLOYEE_RESIGNED and "resignation_date" not in changed
        )
        repo.update(
            db,
            employee_id,
            {**changed, "updater_id": updater_id},
            fill_resignation_date=fill_resignation_date,
        )

    # 员工邮箱变更时同步登录账号，避免两张表长期漂移
    if new_email and existing.user_id is not None:
        user_repo.update(db, existing.user_id, {"email": new_email})

    # 角色落在账号上，通过 user_id 定位（原先按 email 更新，员工没邮箱就静默失效）
    if role_code is not None:
        user_repo.update(db, existing.user_id, {"role": role_code})

    db.commit()

    # 返回库里的真实值，而不是回显请求体
    return _find_employee(db, employee_id)


def delete_employee(
    db: Session,
    employee_id: int,
    hard: bool,
    actor_role: Optional[int] = None,
    actor_employee_id: Optional[int] = None,
) -> Tuple[dict, str]:
    """默认软删除（转为离职），hard 为 True 才物理删除。返回 (数据, 提示文案)。"""
    existing = repo.get_basic(db, employee_id)
    if existing is None:
        raise BusinessError("员工不存在")
    if actor_role == ROLE_ADMIN and existing.role_code != ROLE_EMPLOYEE:
        raise BusinessError("管理员只能删除普通员工档案")
    if actor_role == ROLE_ADMIN and actor_employee_id == employee_id:
        raise BusinessError("管理员不能删除自己的档案")

    subordinates = repo.count_subordinates(db, employee_id)

    if not hard:
        if existing.status == EMPLOYEE_RESIGNED:
            raise BusinessError("该员工已是离职状态")
        repo.update(
            db, employee_id, {"status": EMPLOYEE_RESIGNED}, fill_resignation_date=True
        )
        db.commit()
        message = "员工已转为离职状态，关联登录账号将无法登录"
        if subordinates:
            message += f"（仍是 {subordinates} 名员工的上级领导人，请及时改派）"
        return {"id": employee_id, "status": EMPLOYEE_RESIGNED, "hard": False}, message

    # 物理删除前拦住还挂着下属的情况：外键是 SET NULL，直接删会静默清空
    # 别人的上级领导人
    if subordinates:
        raise BusinessError(f"该员工还是 {subordinates} 名员工的上级领导人，请先改派后再删除")

    repo.delete(db, employee_id)
    if existing.user_id is not None:
        user_repo.delete(db, existing.user_id)
    db.commit()
    return {"id": employee_id, "hard": True}, "员工及其关联记录已删除"
