"""启动入口。应用本体在 app/main.py，这里保留 `python3 main.py` 和 `uvicorn main:app` 两种启动方式。"""

from app.main import app, create_app

__all__ = ["app", "create_app"]


if __name__ == "__main__":
    import uvicorn

    # 使用字符串导入方式支持热重载
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)  # http://localhost:8000/docs#/
