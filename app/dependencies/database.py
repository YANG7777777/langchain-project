"""数据库会话依赖。统一从 app.db.session 导出，避免两处重复实现。"""

from app.db.session import get_db

__all__ = ["get_db"]
