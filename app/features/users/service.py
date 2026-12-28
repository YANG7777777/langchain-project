"""账号业务逻辑。"""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.constants import ROLE_SUPER_ADMIN, get_role_name
from app.core.errors import BusinessError
from app.core.security import hash_password
from app.features.employees import repository as employee_repo
from app.features.users import repository as repo
from app.features.users.schemas import UserAddRequest, UserUpdateRequest


def _to_dict(record) -> dict:
    return {
        "id": record.id,
        "username": record.username,
        "email": record.email,
        "role": record.role,
        "role_name": get_role_name(record.role),
        "employee_id": record.employee_id,
        "employee_name": record.employee_name,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _find_user(db: Session, user_id: int) -> Optional[dict]:
    record = repo.get_detail(db, user_id)
    return _to_dict(record) if record else None


def _is_last_super_admin(db: Session, user) -> bool:
    return (
        user.role == ROLE_SUPER_ADMIN
        and repo.count_by_role(db, ROLE_SUPER_ADMIN, exclude_id=user.id) == 0
    )


def get_user(db: Session, user_id: int) -> dict:
    user = _find_user(db, user_id)
    if user is None:
        raise BusinessError("用户不存在")
    return user


def list_users(
    db: Session,
    *,
    user_id: Optional[int],
    username: Optional[str],
    employee_name: Optional[str],
    role: Optional[int],
    page: int,
    page_size: int,
) -> Tuple[List[dict], int]:
    rows, total = repo.search(
        db,
        user_id=user_id,
        username=username,
        employee_name=employee_name,
        role=role,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return [_to_dict(r) for r in rows], total


def create_user(db: Session, request: UserAddRequest) -> Optional[dict]:
    # 用户名和邮箱都是唯一索引，原先只查了邮箱，用户名重复会直接抛数据库异常
    if repo.username_taken(db, request.username):
        raise BusinessError(f"用户名 {request.username} 已存在")
    if repo.email_taken(db, request.email):
        raise BusinessError(f"邮箱 {request.email} 已存在")

    user_id = repo.insert(
        db,
        username=request.username,
        password_hash=hash_password(request.password),
        email=request.email,
        role=request.role,
    )
    db.commit()
    return _find_user(db, user_id)


def update_user(db: Session, user_id: int, request: UserUpdateRequest) -> Optional[dict]:
    existing = repo.get_role(db, user_id)
    if existing is None:
        raise BusinessError("用户不存在")

    updates: dict = {}
    if request.username is not None:
        if repo.username_taken(db, request.username, exclude_id=user_id):
            raise BusinessError(f"用户名 {request.username} 已存在")
        updates["username"] = request.username

    if request.email is not None:
        if repo.email_taken(db, request.email, exclude_id=user_id):
            raise BusinessError(f"邮箱 {request.email} 已存在")
        updates["email"] = request.email

    if request.password is not None:
        updates["password"] = hash_password(request.password)

    if request.role is not None:
        # 不允许把最后一个超管降级，否则没人能再管理系统
        if request.role != ROLE_SUPER_ADMIN and _is_last_super_admin(db, existing):
            raise BusinessError("系统至少需要保留一个超管，不能降级最后一个超管")
        updates["role"] = request.role

    if not updates:
        raise BusinessError("没有需要更新的字段")

    repo.update(db, user_id, updates)
    # 账号邮箱变更时同步员工档案的邮箱，避免两张表的邮箱长期不一致
    if "email" in updates:
        employee_repo.update_email_by_user_id(db, user_id, updates["email"])
    db.commit()

    # 返回库里的真实值，原先是回显请求体，没传的字段会返回 null
    return _find_user(db, user_id)


def delete_user(db: Session, user_id: int) -> Tuple[dict, str]:
    """返回 (数据, 提示文案)。"""
    existing = repo.get_role(db, user_id)
    if existing is None:
        raise BusinessError("用户不存在")
    if _is_last_super_admin(db, existing):
        raise BusinessError("系统至少需要保留一个超管，不能删除最后一个超管")

    linked = employee_repo.get_by_user_id(db, user_id)

    # employees.user_id 外键是 ON DELETE SET NULL，员工档案会保留但失去登录账号
    repo.delete(db, user_id)
    db.commit()

    message = "删除用户成功"
    if linked:
        message += f"（员工「{linked.name}」的档案已保留，但不再有登录账号）"
    return {"id": user_id, "employee_id": linked.id if linked else None}, message
