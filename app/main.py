"""FastAPI 应用工厂。"""

from fastapi import FastAPI

from app.core.crypto import init_crypto
from app.core.middleware import add_middlewares
from app.features.ai.router import router as ai_router
from app.features.auth.router import router as auth_router
from app.features.blogs.router import router as blogs_router
from app.features.clock_records.router import router as clock_records_router
from app.features.departments.router import router as departments_router
from app.features.employees.router import router as employees_router
from app.features.leave.router import router as leave_router
from app.features.overtime.router import router as overtime_router
from app.features.permissions.router import router as permissions_router
from app.features.roles.router import router as roles_router
from app.features.users.router import router as users_router

# 顺序即 /docs 里的分组顺序
ROUTERS = (
    blogs_router,
    ai_router,
    users_router,
    auth_router,
    roles_router,
    departments_router,
    employees_router,
    permissions_router,
    clock_records_router,
    leave_router,
    overtime_router,
)


def create_app() -> FastAPI:
    init_crypto()

    _app = FastAPI(
        description="HR 人事考勤 API，附带 LangChain 对话能力",
        version="0.1.0",
        title="HR API",
        docs_url="/docs",
        redoc_url="/redoc",
    )
    add_middlewares(_app)
    for router in ROUTERS:
        _app.include_router(router)
    return _app


app = create_app()
