"""部门管理。对齐员工模块的统一响应与异常处理。"""

from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.dependencies.database import get_db
from app.utils.response import fail, fail_internal, ok

router = APIRouter(tags=["Departments"])


class DepartmentAddRequest(BaseModel):
    dept_name: Optional[str] = Field(None, min_length=1, max_length=100, description="部门名称，不填则使用 dept_code")
    dept_code: Optional[str] = Field(None, max_length=50, description="部门编码")
    parent_dept_code: Optional[str] = Field(None, max_length=50, description="上级部门编码")


class DepartmentUpdateRequest(BaseModel):
    dept_name: Optional[str] = Field(None, min_length=1, max_length=100, description="部门名称")
    dept_code: Optional[str] = Field(None, max_length=50, description="部门编码")
    parent_dept_code: Optional[str] = Field(None, max_length=50, description="上级部门编码")


DEPT_COLUMNS = """
    id, dept_name, dept_code, parent_id, parent_name, creator_id, updater_id,
    DATE_FORMAT(created_at, '%Y-%m-%d %H:%i:%s') as created_at,
    DATE_FORMAT(updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
"""


def _row_to_dept(record) -> dict:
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


def _resolve_parent(db: Session, parent_dept_code: Optional[str]):
    if parent_dept_code is None:
        return None, None
    parent = db.execute(
        text("SELECT id, dept_name FROM departments WHERE dept_code = :code LIMIT 1"),
        {"code": parent_dept_code},
    ).fetchone()
    if parent is None:
        raise ValueError(f"上级部门编码 {parent_dept_code} 不存在")
    return parent.id, parent.dept_name


def _fetch_dept(db: Session, dept_id: int):
    return db.execute(
        text(f"SELECT {DEPT_COLUMNS} FROM departments WHERE id = :id LIMIT 1"),
        {"id": dept_id},
    ).fetchone()


@router.get("/departments/all")
async def departments_all(
    id: Optional[int] = None,
    dept_name: Optional[str] = None,
    db: Session = Depends(get_db),
):
    try:
        where_clauses = []
        params = {}
        if id is not None:
            where_clauses.append("d.id = :id")
            params["id"] = id
        if dept_name is not None:
            where_clauses.append("d.dept_name LIKE :dept_name")
            params["dept_name"] = f"%{dept_name}%"

        where_sql = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
        records = db.execute(
            text(
                f"""
                SELECT d.id, d.dept_name, d.dept_code, d.parent_id, d.parent_name,
                       d.creator_id, d.updater_id,
                       DATE_FORMAT(d.created_at, '%Y-%m-%d %H:%i:%s') as created_at,
                       DATE_FORMAT(d.updated_at, '%Y-%m-%d %H:%i:%s') as updated_at
                FROM departments d
                {where_sql}
                ORDER BY d.id ASC
                """
            ),
            params,
        ).fetchall()
        dept_list = [_row_to_dept(r) for r in records]
        return ok({"list": dept_list, "total": len(dept_list)}, "查询部门列表成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询部门列表")
    except Exception as e:
        return fail_internal(e, "查询部门列表")


@router.get("/departments/detail/{id}")
async def departments_detail(id: int, db: Session = Depends(get_db)):
    try:
        record = _fetch_dept(db, id)
        if record is None:
            return fail("部门不存在")
        return ok(_row_to_dept(record), "查询部门详情成功")
    except SQLAlchemyError as e:
        return fail_internal(e, "查询部门详情")
    except Exception as e:
        return fail_internal(e, "查询部门详情")


@router.post("/departments/add")
async def departments_add(
    request: DepartmentAddRequest,
    creator_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        dept_name = request.dept_name or request.dept_code
        if not dept_name:
            return fail("部门名称或部门编码至少填写一项")

        if request.dept_code:
            exists = db.execute(
                text("SELECT id FROM departments WHERE dept_code = :code LIMIT 1"),
                {"code": request.dept_code},
            ).fetchone()
            if exists:
                return fail(f"部门编码 {request.dept_code} 已存在")

        name_exists = db.execute(
            text("SELECT id FROM departments WHERE dept_name = :name LIMIT 1"),
            {"name": dept_name},
        ).fetchone()
        if name_exists:
            return fail(f"部门名称「{dept_name}」已存在")

        parent_id, parent_name = _resolve_parent(db, request.parent_dept_code)

        result = db.execute(
            text(
                """
                INSERT INTO departments
                    (dept_name, dept_code, parent_id, parent_name, creator_id, updater_id, created_at, updated_at)
                VALUES
                    (:dept_name, :dept_code, :parent_id, :parent_name, :creator_id, :updater_id, NOW(), NOW())
                """
            ),
            {
                "dept_name": dept_name,
                "dept_code": request.dept_code,
                "parent_id": parent_id,
                "parent_name": parent_name,
                "creator_id": creator_id,
                "updater_id": creator_id,
            },
        )
        db.commit()
        created = _fetch_dept(db, result.lastrowid)
        return ok(_row_to_dept(created) if created else {"id": result.lastrowid}, "新增部门成功")
    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "新增部门")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "新增部门")


@router.put("/departments/update/{id}")
async def departments_update(
    id: int,
    request: DepartmentUpdateRequest,
    updater_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    try:
        existing = db.execute(
            text("SELECT id, dept_code FROM departments WHERE id = :id LIMIT 1"),
            {"id": id},
        ).fetchone()
        if existing is None:
            return fail("部门不存在")

        if request.dept_name:
            conflict = db.execute(
                text(
                    "SELECT id FROM departments WHERE dept_name = :name AND id != :id LIMIT 1"
                ),
                {"name": request.dept_name, "id": id},
            ).fetchone()
            if conflict:
                return fail(f"部门名称「{request.dept_name}」已存在")

        if request.dept_code:
            conflict = db.execute(
                text(
                    "SELECT id FROM departments WHERE dept_code = :code AND id != :id LIMIT 1"
                ),
                {"code": request.dept_code, "id": id},
            ).fetchone()
            if conflict:
                return fail(f"部门编码 {request.dept_code} 已存在")

            if existing.dept_code and existing.dept_code != request.dept_code:
                employee_count = db.execute(
                    text("SELECT COUNT(*) as count FROM employees WHERE dept_code = :code"),
                    {"code": existing.dept_code},
                ).fetchone().count
                if employee_count > 0:
                    return fail(f"该部门下还有 {employee_count} 名员工，不能修改部门编码")

        updates = {}
        if request.dept_name is not None:
            updates["dept_name"] = request.dept_name
        if request.dept_code is not None:
            updates["dept_code"] = request.dept_code
        if request.parent_dept_code is not None:
            parent_id, parent_name = _resolve_parent(db, request.parent_dept_code)
            updates["parent_id"] = parent_id
            updates["parent_name"] = parent_name

        if not updates:
            return fail("没有需要更新的字段")

        updates["updater_id"] = updater_id
        set_sql = ", ".join(f"{field} = :{field}" for field in updates)
        db.execute(
            text(f"UPDATE departments SET {set_sql}, updated_at = NOW() WHERE id = :id"),
            {**updates, "id": id},
        )

        # 部门改名时同步员工档案里冗余的 department_name
        if request.dept_name:
            db.execute(
                text(
                    """
                    UPDATE employees e
                    JOIN departments d ON d.dept_code = e.dept_code
                    SET e.department_name = d.dept_name, e.updated_at = NOW()
                    WHERE d.id = :id
                    """
                ),
                {"id": id},
            )

        db.commit()
        return ok(_row_to_dept(_fetch_dept(db, id)), "修改部门成功")
    except ValueError as e:
        db.rollback()
        return fail(str(e))
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "修改部门")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "修改部门")


@router.delete("/departments/delete/{id}")
async def departments_delete(id: int, db: Session = Depends(get_db)):
    try:
        existing = db.execute(
            text("SELECT id, dept_name, dept_code FROM departments WHERE id = :id LIMIT 1"),
            {"id": id},
        ).fetchone()
        if existing is None:
            return fail("部门不存在")

        sub_count = db.execute(
            text("SELECT COUNT(*) as count FROM departments WHERE parent_id = :id"),
            {"id": id},
        ).fetchone().count
        if sub_count > 0:
            return fail(f"该部门下还有 {sub_count} 个子部门，请先删除子部门")

        if existing.dept_code:
            employee_count = db.execute(
                text("SELECT COUNT(*) as count FROM employees WHERE dept_code = :code"),
                {"code": existing.dept_code},
            ).fetchone().count
            if employee_count > 0:
                return fail(f"该部门下还有 {employee_count} 名员工，请先调整这些员工的部门")

        db.execute(text("DELETE FROM departments WHERE id = :id"), {"id": id})
        db.commit()
        return ok({"id": id}, "删除部门成功")
    except SQLAlchemyError as e:
        db.rollback()
        return fail_internal(e, "删除部门")
    except Exception as e:
        db.rollback()
        return fail_internal(e, "删除部门")
