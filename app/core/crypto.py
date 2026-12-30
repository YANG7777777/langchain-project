"""登录密码传输用的 RSA 加解密。"""

import base64
import logging
import os
from pathlib import Path

import rsa

from app.core.config import APP_ENV

logger = logging.getLogger("app.crypto")

_KEY_DIR = Path(__file__).resolve().parent
PRIVATE_KEY_PATH = Path(os.getenv("RSA_PRIVATE_KEY_PATH", _KEY_DIR / "rsa_private_key.pem"))
PUBLIC_KEY_PATH = Path(os.getenv("RSA_PUBLIC_KEY_PATH", _KEY_DIR / "rsa_public_key.pem"))


def init_crypto() -> None:
    """启动时调用：密钥对不完整则生成一份。"""
    if PRIVATE_KEY_PATH.exists() and PUBLIC_KEY_PATH.exists():
        logger.debug("RSA密钥对已存在，跳过生成")
        return
    if APP_ENV == "production":
        raise RuntimeError(
            "生产环境必须通过 RSA_PRIVATE_KEY_PATH / RSA_PUBLIC_KEY_PATH 提供 RSA 密钥文件"
        )

    logger.info("生成RSA密钥对...")
    pubkey, privkey = rsa.newkeys(2048)
    PRIVATE_KEY_PATH.write_bytes(privkey.save_pkcs1())
    PUBLIC_KEY_PATH.write_bytes(pubkey.save_pkcs1())
    logger.info("RSA密钥对生成完成")


def get_public_key_string() -> str:
    """获取格式化的公钥字符串（用于前端）"""
    return PUBLIC_KEY_PATH.read_text(encoding="utf-8")


def rsa_encrypt(data: str) -> str:
    """使用RSA公钥加密数据"""
    pubkey = rsa.PublicKey.load_pkcs1(PUBLIC_KEY_PATH.read_bytes())
    return rsa.encrypt(data.encode("utf-8"), pubkey).hex()


def rsa_decrypt(encrypted_data: str) -> str:
    """使用RSA私钥解密数据，支持十六进制和 Base64。"""
    privkey = rsa.PrivateKey.load_pkcs1(PRIVATE_KEY_PATH.read_bytes())

    for decode in (bytes.fromhex, base64.b64decode):
        try:
            return rsa.decrypt(decode(encrypted_data), privkey).decode("utf-8")
        except Exception:
            continue

    raise ValueError("解密失败：既不是有效的十六进制格式，也不是有效的Base64格式")
