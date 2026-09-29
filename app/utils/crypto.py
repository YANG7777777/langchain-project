import base64
import logging
import os

import rsa

logger = logging.getLogger("app.crypto")

# 密钥文件路径
PRIVATE_KEY_PATH = "app/utils/rsa_private_key.pem"
PUBLIC_KEY_PATH = "app/utils/rsa_public_key.pem"


def generate_rsa_keys():
    """生成RSA密钥对并保存到文件"""
    if not os.path.exists(PRIVATE_KEY_PATH) or not os.path.exists(PUBLIC_KEY_PATH):
        logger.info("生成RSA密钥对...")
        (pubkey, privkey) = rsa.newkeys(2048)

        with open(PRIVATE_KEY_PATH, "wb") as f:
            f.write(privkey.save_pkcs1())

        with open(PUBLIC_KEY_PATH, "wb") as f:
            f.write(pubkey.save_pkcs1())

        logger.info("RSA密钥对生成完成")
    else:
        logger.debug("RSA密钥对已存在，跳过生成")


def get_public_key():
    """获取RSA公钥"""
    with open(PUBLIC_KEY_PATH, "rb") as f:
        return rsa.PublicKey.load_pkcs1(f.read())


def get_private_key():
    """获取RSA私钥"""
    with open(PRIVATE_KEY_PATH, "rb") as f:
        return rsa.PrivateKey.load_pkcs1(f.read())


def rsa_encrypt(data):
    """使用RSA公钥加密数据"""
    pubkey = get_public_key()
    encrypted = rsa.encrypt(data.encode("utf-8"), pubkey)
    return encrypted.hex()


def rsa_decrypt(encrypted_data):
    """使用RSA私钥解密数据，支持十六进制和 Base64。"""
    privkey = get_private_key()

    try:
        decrypted = rsa.decrypt(bytes.fromhex(encrypted_data), privkey)
        return decrypted.decode("utf-8")
    except Exception:
        pass

    try:
        encrypted_bytes = base64.b64decode(encrypted_data)
        decrypted = rsa.decrypt(encrypted_bytes, privkey)
        return decrypted.decode("utf-8")
    except Exception:
        pass

    raise ValueError("解密失败：既不是有效的十六进制格式，也不是有效的Base64格式")


def get_public_key_string():
    """获取格式化的公钥字符串（用于前端）"""
    with open(PUBLIC_KEY_PATH, "rb") as f:
        return f.read().decode("utf-8")


def init_crypto():
    """初始化加密模块"""
    generate_rsa_keys()


if __name__ == "__main__":
    init_crypto()
    test_data = "123456"
    encrypted = rsa_encrypt(test_data)
    decrypted = rsa_decrypt(encrypted)
    print(f"原始数据: {test_data}")
    print(f"加密后: {encrypted}")
    print(f"解密后: {decrypted}")
    print(f"解密是否成功: {test_data == decrypted}")
