"""drop unused blogs table

Revision ID: c13b1f05bcd5
Revises: a498f887d288
Create Date: 2026-12-29 20:08:49.808000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = 'c13b1f05bcd5'
down_revision: Union[str, Sequence[str], None] = 'a498f887d288'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """删除已废弃的 blogs 表。基线迁移不建这张表，新环境里没有，所以要用 IF EXISTS。"""
    op.execute("DROP TABLE IF EXISTS blogs")


def downgrade() -> None:
    """只恢复表结构，数据无法恢复。"""
    op.create_table('blogs',
    sa.Column('id', mysql.INTEGER(), autoincrement=True, nullable=False),
    sa.Column('title', mysql.VARCHAR(charset='utf8mb4', collation='utf8mb4_0900_ai_ci', length=45), nullable=False),
    sa.Column('content', mysql.LONGTEXT(charset='utf8mb4', collation='utf8mb4_0900_ai_ci'), nullable=False),
    sa.Column('createAt', mysql.DATETIME(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=True),
    sa.Column('author', mysql.VARCHAR(charset='utf8mb4', collation='utf8mb4_0900_ai_ci', length=45), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    mysql_collate='utf8mb4_0900_ai_ci',
    mysql_default_charset='utf8mb4',
    mysql_engine='InnoDB'
    )
