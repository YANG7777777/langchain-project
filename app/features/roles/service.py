"""角色业务逻辑。"""

from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.errors import BusinessError
from app.features.roles import repository as repo
from app.features.roles.schemas import RoleAddRequest, RoleUpdateRequest
from app.features.users import repository as user_repo


def _to_dict(record) -> dict:
    return {
        "id": record.id,
        "role_name": record.role_name,
        "role_code": record.role_code,
        "role_id": record.role_id,
        "creator_id": record.creator_id,
        "updater_id": record.updater_id,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _find_role(db: Session, role_id: int) -> Optional[dict]:
    record = repo.get(db, role_id)
    return _to_dict(record) if record else None


def get_role(db: Session, role_id: int) -> dict:
    role = _find_role(db, role_id)
    if role is None:
        raise BusinessError("角色不存在")
    return role


def list_roles(
    db: Session, *, role_id: Optional[int], role_name: Optional[str], limit: int
) -> List[dict]:
    return [_to_dict(r) for r in repo.search(db, role_id=role_id, role_name=role_name, limit=limit)]


def create_role(
    db: Session, request: RoleAddRequest, creator_id: Optional[int]
) -> Optional[dict]:
    # role_code 决定了 users.role 能匹配到哪个角色，重复会让整个权限体系错乱
    if repo.get_id_by_code(db, request.role_code) is not None:
        raise BusinessError(f"角色代码 {request.role_code} 已存在")
    if repo.name_taken(db, request.role_name):
        raise BusinessError(f"角色名称 {request.role_name} 已存在")
    if request.role_id is not None and repo.get(db, request.role_id) is None:
        raise BusinessError(f"父角色（roles.id={request.role_id}）不存在")

    role_id = repo.insert(
        db,
        role_name=request.role_name,
        role_code=request.role_code,
        role_id=request.role_id,
        creator_id=creator_id,
    )
    db.commit()
    return _find_role(db, role_id)


def update_role(
    db: Session, role_id: int, request: RoleUpdateRequest, updater_id: Optional[int]
) -> Optional[dict]:
    get_role(db, role_id)

    updates: dict = {}
    if request.role_name is not None:
        if repo.name_taken(db, request.role_name, exclude_id=role_id):
            raise BusinessError(f"角色名称 {request.role_name} 已存在")
        updates["role_name"] = request.role_name

    if request.role_id is not None:
        if request.role_id == role_id:
            raise BusinessError("父角色不能是自己")
        if repo.get(db, request.role_id) is None:
            raise BusinessError(f"父角色（roles.id={request.role_id}）不存在")
        updates["role_id"] = request.role_id

    if not updates:
        raise BusinessError("没有需要更新的字段")

    updates["updater_id"] = updater_id
    repo.update(db, role_id, updates)
    db.commit()
    return _find_role(db, role_id)


def delete_role(db: Session, role_id: int) -> None:
    role = get_role(db, role_id)

    # 删掉还有人在用的角色，会让这些账号的角色名查不出来
    in_use = user_repo.count_by_role(db, role["role_code"])
    if in_use:
        raise BusinessError(f"该角色下还有 {in_use} 个账号，请先调整这些账号的角色")

    children = repo.count_children(db, role_id)
    if children:
        raise BusinessError(f"该角色下还有 {children} 个子角色，请先处理子角色")

    repo.delete(db, role_id)
    db.commit()
