"""应用配置。所有环境变量只在这里读取，其他模块从这里导入。"""

import logging
import os

from dotenv import load_dotenv

# 必须先于下面的 os.getenv 执行，保证 .env 里的每一项都能生效
load_dotenv()

# 数据库
DATABASE_URL = os.getenv("DATABASE_URL")
DATABASE_ECHO = os.getenv("DATABASE_ECHO", "false").lower() == "true"

# JWT：未配置时用开发占位值，生产必须设置 JWT_SECRET_KEY
# 占位值都写在公开的代码里，任何人都能拿它伪造登录，所以用到时要告警
_PLACEHOLDER_JWT_KEYS = {"dev-only-change-me", "please-change-to-a-long-random-string"}
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY") or os.getenv("SECRET_KEY") or "dev-only-change-me"
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
if APP_ENV == "production" and JWT_SECRET_KEY in _PLACEHOLDER_JWT_KEYS:
    raise RuntimeError("生产环境必须配置随机 JWT_SECRET_KEY，不能使用占位值")
if JWT_SECRET_KEY in _PLACEHOLDER_JWT_KEYS:
    logging.getLogger("app.config").warning(
        "JWT_SECRET_KEY 未配置或仍是占位值，任何人都能伪造登录。请在 .env 中设置随机密钥，生成方法："
        'python3 -c "import secrets; print(secrets.token_urlsafe(48))"'
    )
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30"))

# CORS：前端域名，多个用逗号分隔
CORS_ORIGINS = [
    origin.strip() for origin in os.getenv("CORS_ORIGINS", "*").split(",") if origin.strip()
] or ["*"]

if APP_ENV == "production" and "*" in CORS_ORIGINS:
    raise RuntimeError("生产环境必须配置具体的 CORS_ORIGINS，不能使用 *")

# 大模型
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
LLM_BASE_URL = os.getenv("BASE_URL")
LLM_MODEL_NAME = os.getenv("MODEL_NAME")
