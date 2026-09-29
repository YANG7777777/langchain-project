##
# CORS + JWT 鉴权中间件。
# 生产请通过环境变量 CORS_ORIGINS 配置前端域名（逗号分隔）。
##

import os

# 是 FastAPI 内置的跨域处理中间件，核心作用是解决前后端分离架构中浏览器拦截跨域请求的安全问题。
from fastapi.middleware.cors import CORSMiddleware

from app.dependencies.auth import AuthMiddleware


def add_cors_middleware(app):
    raw = os.getenv("CORS_ORIGINS", "*").strip()
    origins = [o.strip() for o in raw.split(",") if o.strip()] or ["*"]

    # 浏览器规范：allow_origins=["*"] 时不能同时 allow_credentials=True
    allow_credentials = origins != ["*"]

    # 后添加的中间件先执行：先 CORS 再鉴权，保证预检与 401 都带 CORS 头
    app.add_middleware(AuthMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )
