##
# 中间件依赖模块
# 为 FastAPI 应用配置 CORS（跨域资源共享） 中间件。它的主要功能是解决前后端分离开发中常见的“跨域拦截”问题
#
# ##

from fastapi.middleware.cors import CORSMiddleware

def add_cors_middleware(app):
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # 允许所有来源（生产环境应限制）
        allow_credentials=True,
        allow_methods=["*"],  # 允许所有 HTTP 方法
        allow_headers=["*"],  # 允许所有请求头
    )


    # app.add_middleware(
    #     CORSMiddleware,
    #     allow_origins=["https://www.your-site.com"],  # 明确指定你的前端域名
    #     allow_credentials=True,                       # 允许携带 Cookie
    #     allow_methods=["GET", "POST", "PUT", "DELETE"], # 只开放需要的方法
    #     allow_headers=["Authorization", "Content-Type"], # 只允许必要的请求头
    # )