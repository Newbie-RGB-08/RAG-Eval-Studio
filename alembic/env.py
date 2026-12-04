"""Alembic 环境配置（生产 MySQL 迁移使用）。

测试环境由 pytest conftest 的 Base.metadata.create_all 建表，不走迁移。
"""

from sqlalchemy import create_engine

from alembic import context
from app.core.config import get_settings
from app.core.database import Base
from app.models import entities  # noqa: F401  确保模型被注册

config = context.config
settings = get_settings()


def run_migrations_online() -> None:
    engine = create_engine(settings.DATABASE_URL)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
