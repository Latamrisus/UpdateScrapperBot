from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy import Column, DateTime, MetaData, func
from sqlalchemy.ext.asyncio import (
    AsyncAttrs,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from scrapper_service.settings.postgres import postgres_settings

DATABASE_URL = (
    f"postgresql+asyncpg://{postgres_settings.POSTGRES_USER}:{postgres_settings.POSTGRES_PASSWORD}@{postgres_settings.POSTGRES_HOST}"
    f":{postgres_settings.POSTGRES_PORT}/{postgres_settings.POSTGRES_DB}"
)


class Base(DeclarativeBase, AsyncAttrs):
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


metadata = MetaData()

engine = create_async_engine(DATABASE_URL, echo=True)
async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session


@asynccontextmanager
async def get_session_context() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session
