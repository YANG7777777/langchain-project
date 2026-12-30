"""登录业务逻辑。

本域没有自己的表，账号和员工数据通过 users / employees 的 repository 读取。
"""

from sqlalchemy.orm import Session

from app.core.constants import EMPLOYEE_RESIGNED, get_role_name
from app.core.crypto import rsa_decrypt
from app.core.errors import BusinessError
from app.core.security import create_access_token, verify_password
from app.features.employees import repository as employee_repo
from app.features.users import repository as user_repo


def login(db: Session, username: str, password: str) -> dict:
    user = user_repo.get_credentials(db, username)

    try:
        decrypted_password = rsa_decrypt(password)
    except Exception:
        # 统一返回登录失败，避免暴露传输格式或用户名是否存在
        raise BusinessError("用户名或密码错误")

    # 用户不存在和密码错误返回同一句文案，避免被用来枚举用户名
    if user is None or not verify_password(decrypted_password, user.password):
        raise BusinessError("用户名或密码错误")

    # 关联员工已离职则禁止登录（users 暂无 is_active 列，用员工状态兜底）
    employee = employee_repo.get_by_user_id(db, user.id)
    if employee is not None and employee.status == EMPLOYEE_RESIGNED:
        raise BusinessError("账号已停用（员工已离职），如需恢复请联系管理员")

    token_data = {"sub": user.username, "user_id": str(user.id), "role": str(user.role)}
    if employee is not None:
        token_data["employee_id"] = str(employee.id)
    token = create_access_token(data=token_data)
    return {
        "userInfo": {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "role_name": get_role_name(user.role),
            # employee_id 给前端区分「账号 id」与「员工档案 id」，避免请假审批等场景混用
            "employee_id": employee.id if employee is not None else None,
            "employee_name": employee.name if employee is not None else None,
        },
        "token": token,
    }
