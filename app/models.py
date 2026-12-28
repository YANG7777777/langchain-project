"""汇总所有功能域的 ORM 模型。

模型分散在各 features/*/models.py，外键又跨域引用，所以 Alembic 和 init_db.py 必须
通过这里一次性导入，否则 Base.metadata 会缺表。新增模型时记得在这里登记。
"""

from app.features.ai.models import Conversation
from app.features.clock_records.models import ClockRecord
from app.features.departments.models import Department
from app.features.employees.models import Employee
from app.features.leave.models import LeaveApplication
from app.features.overtime.models import OvertimeRequest
from app.features.permissions.models import Menu, RoleMenu
from app.features.roles.models import Role
from app.features.users.models import User

__all__ = [
    "ClockRecord",
    "Conversation",
    "Department",
    "Employee",
    "LeaveApplication",
    "Menu",
    "OvertimeRequest",
    "Role",
    "RoleMenu",
    "User",
]
