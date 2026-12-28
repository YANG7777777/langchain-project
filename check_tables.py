"""列出当前数据库里的所有表（只读）。连接信息取自 .env 的 DATABASE_URL。"""

from sqlalchemy import text

from app.core.database import engine

with engine.connect() as conn:
    tables = conn.execute(text("SHOW TABLES")).fetchall()

print(f"{engine.url.database} 数据库中的表：")
for table in tables:
    print(f"  - {table[0]}")

if tables:
    print(f"\n共 {len(tables)} 个表")
else:
    print("\n数据库中没有表")
