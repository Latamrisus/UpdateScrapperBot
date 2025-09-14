from contextlib import asynccontextmanager
from typing import AsyncIterator, Iterable

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool
from testcontainers.postgres import PostgresContainer

from common.models.link_schema import LinkSchema
from scrapper_service.models.models import Base
from scrapper_service.repositories.orm_repository import (
    OrmChatLinkRepository,
    OrmChatRepository,
    OrmLinkRepository,
)
from scrapper_service.repositories.sql_repository import (
    SqlChatLinkRepository,
    SqlChatRepository,
    SqlLinkRepository,
)


@pytest_asyncio.fixture(scope="session")
async def engine() -> AsyncIterator["Engine"]:  # type: ignore[name‑defined]

    with PostgresContainer("postgres:15-alpine") as pg:
        url = pg.get_connection_url().replace("postgresql+psycopg2://", "postgresql+asyncpg://")
        _engine = create_async_engine(url, future=True, poolclass=NullPool)

        async with _engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        yield _engine

        await _engine.dispose()


@pytest.fixture(scope="session")
def async_session_factory(engine):  # noqa: D401
    return sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest_asyncio.fixture()
async def db_session(_reset_db, async_session_factory):

    async with async_session_factory() as session:
        trans = await session.begin()
        try:
            yield session
        finally:
            if trans.is_active:
                await trans.rollback()
            await session.close()


@pytest_asyncio.fixture(autouse=True)
async def _reset_db(engine):
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE chat, link, chat_link CASCADE"))
    yield


@pytest_asyncio.fixture(params=["orm", "sql"])
async def repos(request, db_session, async_session_factory):
    kind: str = request.param

    if kind == "orm":
        link_repo = OrmLinkRepository(db_session)
        chat_repo = OrmChatRepository(db_session)
        chatlink_repo = OrmChatLinkRepository(db_session)
    else:
        import scrapper_service.models.database as db_mod

        @asynccontextmanager
        async def _ctx():
            yield db_session

        db_mod.get_session_context = _ctx  # type: ignore[attr‑defined]

        link_repo = SqlLinkRepository(db_session)
        chat_repo = SqlChatRepository(db_session)
        chatlink_repo = SqlChatLinkRepository(db_session)

    yield {
        "kind": kind,
        "link_repo": link_repo,
        "chat_repo": chat_repo,
        "chatlink_repo": chatlink_repo,
    }


async def _assert_links_equal(lhs: Iterable[LinkSchema], rhs: Iterable[LinkSchema]):
    assert {l.url for l in lhs} == {r.url for r in rhs}


@pytest.mark.asyncio()
async def test_chat_repository_methods(repos):
    chat_repo = repos["chat_repo"]

    if await chat_repo.has_chat(42):
        await chat_repo.delete_chat(42)

    assert await chat_repo.has_chat(42) is False
    await chat_repo.register_chat(42)
    assert await chat_repo.has_chat(42) is True

    users = await chat_repo.all_users()
    assert 42 in users

    await chat_repo.delete_chat(42)
    assert await chat_repo.has_chat(42) is False


@pytest.mark.asyncio()
async def test_link_repository_methods(repos):
    chat_repo = repos["chat_repo"]
    link_repo = repos["link_repo"]

    await chat_repo.register_chat(1)

    link1 = LinkSchema(url="https://example.com", tags=["python"], filters=["aio"])
    link2 = LinkSchema(url="https://other.com", tags=[], filters=[])

    added1 = await link_repo.add(1, link1)
    assert added1.url == link1.url
    await link_repo.add(1, link2)

    all_links = list(await link_repo.get_all_links())
    await _assert_links_equal(all_links, [link1, link2])

    ok, removed_schema = await link_repo.remove(1, link1.url)
    assert ok is True and removed_schema.url == link1.url

    ok2, _ = await link_repo.remove(1, link1.url)
    assert ok2 is False


@pytest.mark.asyncio()
async def test_chatlink_repository_list(repos):
    chat_repo = repos["chat_repo"]
    link_repo = repos["link_repo"]
    chatlink_repo = repos["chatlink_repo"]

    await chat_repo.register_chat(77)

    a = LinkSchema(url="https://a.com", tags=["a"], filters=[])
    b = LinkSchema(url="https://b.com", tags=["b"], filters=["f"])
    await link_repo.add(77, a)
    await link_repo.add(77, b)

    links = list(await chatlink_repo.list(77))
    await _assert_links_equal(links, [a, b])

    assert list(await chatlink_repo.list(9999)) == []
