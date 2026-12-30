"""员工管理模块的领域常量。

角色此前有三处定义且互相矛盾：账号接口里 2 是「员工」、
登录接口里 2 是「用户」，库里还有一张 roles 表。这里作为唯一声明源，
roles 表是权限体系的事实来源（users.role 关联 roles.role_code）。
"""

# users.role / roles.role_code 的取值
ROLE_SUPER_ADMIN = 0
ROLE_ADMIN = 1
ROLE_EMPLOYEE = 2

# 管理员可处理日常人事/考勤管理；账号与权限体系仅超管可改，避免管理员互相提权。
ADMIN_ROLES = (ROLE_SUPER_ADMIN, ROLE_ADMIN)

ROLE_MAP = {
    ROLE_SUPER_ADMIN: "超管",
    ROLE_ADMIN: "管理员",
    ROLE_EMPLOYEE: "员工",
}

ROLE_CODE_MIN = ROLE_SUPER_ADMIN
ROLE_CODE_MAX = ROLE_EMPLOYEE


def get_role_name(code) -> str:
    """未知角色码返回「未知角色」而不是静默当成员工。"""
    if code is None:
        return "未知角色"
    return ROLE_MAP.get(code, "未知角色")


# employees.status
EMPLOYEE_RESIGNED = 0
EMPLOYEE_ACTIVE = 1

EMPLOYEE_STATUS_MAP = {
    EMPLOYEE_RESIGNED: "离职",
    EMPLOYEE_ACTIVE: "在职",
}

# 性别取值。原先是任意字符串，'男'/'M'/'男性'/'asdf' 都能入库
GENDER_VALUES = ("男", "女", "未知")

# clock_records.status —— 原先 add 写 0/1、clock_out 写 2、模型默认 0，语义没定义过
CLOCK_INCOMPLETE = 0
CLOCK_IN_DONE = 1
CLOCK_COMPLETED = 2

CLOCK_STATUS_MAP = {
    CLOCK_INCOMPLETE: "未完成",
    CLOCK_IN_DONE: "已上班打卡",
    CLOCK_COMPLETED: "已完成",
}

# 审批状态，请假与加班共用
APPROVAL_PENDING = 0
APPROVAL_APPROVED = 1
APPROVAL_REJECTED = 2

APPROVAL_STATUS_MAP = {
    APPROVAL_PENDING: "待审批",
    APPROVAL_APPROVED: "已批准",
    APPROVAL_REJECTED: "已拒绝",
}

# leave_applications.leave_type
LEAVE_TYPE_MAP = {
    0: "事假",
    1: "病假",
    2: "年假",
    3: "婚假",
    4: "产假",
    5: "其他",
}

LEAVE_TYPE_MIN = 0
LEAVE_TYPE_MAX = 5

# 分页上限。原先 pageSize 无上限，pageSize=999999 会把整表拉出来
PAGE_SIZE_DEFAULT = 10
PAGE_SIZE_MAX = 100

# 新员工初始密码长度。实际口令每次随机生成，仅在创建响应里一次性返回。
INITIAL_PASSWORD_LENGTH = 10
