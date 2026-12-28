"""密码哈希与 JWT。"""

import datetime
import secrets
from typing import Dict, Optional

import bcrypt
import jwt

from app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES, JWT_ALGORITHM, JWT_SECRET_KEY
from app.core.constants import INITIAL_PASSWORD_LENGTH

# ---------------------------------------------------------------- 密码


def _truncate_for_bcrypt(password: str) -> bytes:
    """bcrypt 上限是 72 字节而不是 72 字符，中文密码按字符截断会超限报错。"""
    return password.encode("utf-8")[:72]


def hash_password(raw: str) -> str:
    return bcrypt.hashpw(_truncate_for_bcrypt(raw), bcrypt.gensalt()).decode("utf-8")


def verify_password(raw: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash:
        return False
    try:
        return bcrypt.checkpw(_truncate_for_bcrypt(raw), stored_hash.encode("utf-8"))
    except ValueError:
        # 库里存的不是合法的 bcrypt 哈希（例如历史遗留的明文密码）
        return False


def generate_initial_password(length: int = INITIAL_PASSWORD_LENGTH) -> str:
    """生成可读的随机初始密码（字母+数字，排除易混淆字符）。"""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"
    if length < 8:
        length = 8
    return "".join(secrets.choice(alphabet) for _ in range(length))


# ---------------------------------------------------------------- JWT


def create_access_token(
    data: Dict[str, str], expires_delta: Optional[datetime.timedelta] = None
) -> str:
    """创建 JWT 访问令牌。"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.datetime.utcnow() + expires_delta
    else:
        expire = datetime.datetime.utcnow() + datetime.timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[Dict[str, str]]:
    """解码 JWT；无效或过期返回 None。"""
    try:
        return jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
    except jwt.InvalidTokenError:  # ExpiredSignatureError 是它的子类
        return None
