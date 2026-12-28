"""部门业务逻辑。"""

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.errors import BusinessError
from app.features.departments import repository as repo
from app.features.departments.schemas import DepartmentAddRequest, DepartmentUpdateRequest
from app.features.employees import repository as employee_repo


def _to_dict(record) -> dict:
    return {
        "id": record.id,
        "dept_name": record.dept_name,
        "dept_code": record.dept_code,
        "parent_id": record.parent_id,
        "parent_name": record.parent_name,
        "creator_id": record.creator_id,
        "updater_id": record.updater_id,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _resolve_parent(
    db: Session, parent_dept_code: Optional[str]
) -> Tuple[Optional[int], Optional[str]]:
    if parent_dept_code is None:
        return None, None
    parent = repo.get_by_code(db, parent_dept_code)
    if parent is None:
        raise BusinessError(f"上级部门编码 {parent_dept_code} 不存在")
    return parent.id, parent.dept_name


def list_departments(
    db: Session, *, dept_id: Optional[int], dept_name: Optional[str]
) -> List[dict]:
    return [_to_dict(r) for r in repo.search(db, dept_id=dept_id, dept_name=dept_name)]


def get_department(db: Session, dept_id: int) -> dict:
    record = repo.get(db, dept_id)
    if record is None:
        raise BusinessError("部门不存在")
    return _to_dict(record)


def create_department(
    db: Session, request: DepartmentAddRequest, creator_id: Optional[int]
) -> dict:
    dept_name = request.dept_name or request.dept_code
    if not dept_name:
        raise BusinessError("部门名称或部门编码至少填写一项")
    if request.dept_code and repo.code_taken(db, request.dept_code):
        raise BusinessError(f"部门编码 {request.dept_code} 已存在")
    if repo.name_taken(db, dept_name):
        raise BusinessError(f"部门名称「{dept_name}」已存在")

    parent_id, parent_name = _resolve_parent(db, request.parent_dept_code)
    dept_id = repo.insert(
        db,
        dept_name=dept_name,
        dept_code=request.dept_code,
        parent_id=parent_id,
        parent_name=parent_name,
        creator_id=creator_id,
    )
    db.commit()

    created = repo.get(db, dept_id)
    return _to_dict(created) if created else {"id": dept_id}


def update_department(
    db: Session, dept_id: int, request: DepartmentUpdateRequest, updater_id: Optional[int]
) -> dict:
    existing = repo.get(db, dept_id)
    if existing is None:
        raise BusinessError("部门不存在")

    if request.dept_name and repo.name_taken(db, request.dept_name, exclude_id=dept_id):
        raise BusinessError(f"部门名称「{request.dept_name}」已存在")

    if request.dept_code:
        if repo.code_taken(db, request.dept_code, exclude_id=dept_id):
            raise BusinessError(f"部门编码 {request.dept_code} 已存在")
        # employees.dept_code 外键引用这一列，还有员工挂在旧编码上时不能改
        if existing.dept_code and existing.dept_code != request.dept_code:
            employee_count = employee_repo.count_by_dept_code(db, existing.dept_code)
            if employee_count > 0:
                raise BusinessError(f"该部门下还有 {employee_count} 名员工，不能修改部门编码")

    updates: dict = {}
    if request.dept_name is not None:
        updates["dept_name"] = request.dept_name
    if request.dept_code is not None:
        updates["dept_code"] = request.dept_code
    if request.parent_dept_code is not None:
        updates["parent_id"], updates["parent_name"] = _resolve_parent(db, request.parent_dept_code)

    if not updates:
        raise BusinessError("没有需要更新的字段")

    updates["updater_id"] = updater_id
    repo.update(db, dept_id, updates)
    if request.dept_name:
        employee_repo.sync_department_name(db, dept_id)
    db.commit()
    return _to_dict(repo.get(db, dept_id))


def delete_department(db: Session, dept_id: int) -> None:
    existing = repo.get(db, dept_id)
    if existing is None:
        raise BusinessError("部门不存在")

    sub_count = repo.count_children(db, dept_id)
    if sub_count > 0:
        raise BusinessError(f"该部门下还有 {sub_count} 个子部门，请先删除子部门")

    # employees.dept_code 外键是 ON DELETE RESTRICT，这里先给出可读的提示
    if existing.dept_code:
        employee_count = employee_repo.count_by_dept_code(db, existing.dept_code)
        if employee_count > 0:
            raise BusinessError(f"该部门下还有 {employee_count} 名员工，请先调整这些员工的部门")

    repo.delete(db, dept_id)
    db.commit()
