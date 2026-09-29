"""员工管理模块共用的入参校验。

原先的问题：app/routes/userInfo.py 的 parse_date() 解析失败返回 None，而更新语句
的组装逻辑会跳过 None —— 于是传 hire_date="2026-13-45" 接口返回成功、字段却没改。
这里统一改成解析失败直接抛 ValueError，由路由转成明确的业务错误。
"""

import re
from datetime import date, datetime
from typing import Optional

PHONE_RE = re.compile(r"^1[3-9]\d{9}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")


def parse_date_strict(value: Optional[str], field: str) -> Optional[date]:
    """解析 YYYY-MM-DD。空值返回 None，格式非法抛 ValueError。"""
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    try:
        return datetime.strptime(str(value).strip(), DATE_FORMAT).date()
    except ValueError:
        raise ValueError(f"{field} 日期格式不正确，应为 YYYY-MM-DD，收到 '{value}'")


def parse_datetime_strict(value: Optional[str], field: str) -> Optional[datetime]:
    """解析日期时间，容忍几种常见写法。格式非法抛 ValueError。"""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    raw = str(value).strip()
    for fmt in DATETIME_FORMATS:
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    raise ValueError(f"{field} 时间格式不正确，应为 YYYY-MM-DD HH:MM:SS，收到 '{value}'")


def parse_time_strict(value: Optional[str], field: str):
    """解析 HH:MM 或 HH:MM:SS。格式非法抛 ValueError。"""
    if value is None or value == "":
        return None
    raw = str(value).strip()
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(raw, fmt).time()
        except ValueError:
            continue
    raise ValueError(f"{field} 时间格式不正确，应为 HH:MM 或 HH:MM:SS，收到 '{value}'")


def validate_phone(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return None
    raw = value.strip()
    if not PHONE_RE.match(raw):
        raise ValueError(f"手机号格式不正确: '{value}'")
    return raw


def validate_email(value: Optional[str]) -> Optional[str]:
    if value is None or value == "":
        return None
    raw = value.strip()
    if len(raw) > 100 or not EMAIL_RE.match(raw):
        raise ValueError(f"邮箱格式不正确: '{value}'")
    return raw
