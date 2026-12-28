"""业务异常，以及把异常统一翻译成响应信封的路由装饰器。

service 层只管抛 ``BusinessError``，不感知 HTTP；各路由不再重复写 try/except。
"""

from functools import wraps
from typing import Callable

from app.core.response import fail, fail_internal


class BusinessError(Exception):
    """业务错误：文案会原样展示给用户。"""


def handle_errors(action: str, *, expose_value_error: bool = False) -> Callable:
    """包住路由函数，出错时回滚事务并返回 ``{status: "error", ...}``。

    Args:
        action: 操作名，用于系统错误的文案，例如「新增员工」
        expose_value_error: 该接口的 service 会用 ``parse_*_strict`` 解析入参时设为
            True，解析失败的 ValueError 按业务错误返回；否则按系统错误处理，只给
            前端通用文案和错误编号。

    必须写在 ``@router.xxx`` 下面（先包装、再注册）。
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs):
            db = kwargs.get("db")
            try:
                return await func(*args, **kwargs)
            except Exception as exc:
                if db is not None:
                    db.rollback()
                if isinstance(exc, BusinessError) or (
                    expose_value_error and isinstance(exc, ValueError)
                ):
                    return fail(str(exc))
                return fail_internal(exc, action)

        return wrapper

    return decorator
