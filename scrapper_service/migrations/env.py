from logging.config import fileConfig

from alembic import context
from models.database import DATABASE_URL, Base
from models.models import *
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine


# Чтение конфигурации Alembic
config = context.config

# Логирование
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Подключение метаданных моделей
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Запуск миграций в оффлайн-режиме."""
    url = DATABASE_URL
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Запуск миграций в онлайн-режиме."""
    connectable = create_async_engine(
        DATABASE_URL,
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)


def do_run_migrations(connection) -> None:
    """Выполнение миграций с предоставленным подключением."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,  # Учитывать изменения типов данных
    )

    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    import asyncio

    asyncio.run(run_migrations_online())
