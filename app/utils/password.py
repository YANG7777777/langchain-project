"""密码相关工具。"""

import secrets

from app.constants import INITIAL_PASSWORD_LENGTH


def generate_initial_password(length: int = INITIAL_PASSWORD_LENGTH) -> str:
    """生成可读的随机初始密码（字母+数字，排除易混淆字符）。"""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    if length < 8:
        length = 8
    return "".join(secrets.choice(alphabet) for _ in range(length))


def truncate_for_bcrypt(password: str) -> bytes:
    """bcrypt 上限是 72 字节，按字节截断。"""
    return password.encode("utf-8")[:72]
