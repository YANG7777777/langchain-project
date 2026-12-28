"""统一的接口返回体。

前端消费的信封是 ``{status, message, data}``，且业务错误也走 HTTP 200，这里保持不变。
改掉的是原先每个路由都把 ``str(e)`` 原文返给前端的做法 —— 那会泄露表名和 SQL 细节，
且前端拿到一坨异常文本也没法用。现在异常完整记进服务端日志，只把通用文案 +
错误码返回。
"""

import logging
import uuid
from typing import Any, Optional

logger = logging.getLogger("app.hr")


def ok(data: Any = None, message: str = "success") -> dict:
    return {"status": "ok", "message": message, "data": data}


def fail(message: str, data: Any = None) -> dict:
    """业务错误：文案是给用户看的，可以直接展示。"""
    return {"status": "error", "message": message, "data": data}


def page(items: list, total: int, current: int, page_size: int, message: str = "success") -> dict:
    """列表接口统一的分页返回体。

    原先四个列表接口有四种形状（有的直接塞数组、有的 {list,total}、有的
    {list,page,pageSize,total,totalPages}）。这里统一成一份，并同时保留 page /
    totalPages 两个旧字段名，让已经在用它们的前端不受影响。
    """
    total_pages = (total + page_size - 1) // page_size if page_size else 0
    return ok(
        {
            "list": items,
            "total": total,
            "current": current,
            "pageSize": page_size,
            "page": current,
            "totalPages": total_pages,
        },
        message,
    )


def fail_internal(exc: Exception, action: str, trace_id: Optional[str] = None) -> dict:
    """系统错误：完整异常进日志，前端只拿到通用文案 + 可用于排查的 trace_id。"""
    trace_id = trace_id or uuid.uuid4().hex[:12]
    logger.exception("[%s] %s 失败: %s", trace_id, action, exc)
    return fail(f"{action}失败，请稍后重试（错误编号 {trace_id}）")
