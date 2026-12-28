"""全局中间件：CORS + JWT 鉴权。

生产请通过环境变量 CORS_ORIGINS 配置前端域名（逗号分隔）。
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.auth import AuthMiddleware
from app.core.config import CORS_ORIGINS


def add_middlewares(app: FastAPI) -> None:
    # 后添加的中间件先执行：先 CORS 再鉴权，保证预检与 401 都带 CORS 头
    app.add_middleware(AuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        # 浏览器规范：allow_origins=["*"] 时不能同时 allow_credentials=True
        allow_credentials=CORS_ORIGINS != ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
