import asyncio
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from telethon import TelegramClient
from telethon.events import NewMessage

from bot_service.clients.scrapper_http_client import ScrapperHttpClient
from scrapper_service.api.links import router as links_router
from scrapper_service.dependencies import (
    get_chat_link_repository,
    get_chat_repository,
    get_link_repository,
)
from scrapper_service.models.database import get_async_session
from scrapper_service.repositories import (
    ChatLinkRepository,
    ChatRepository,
    LinkRepository,
)


@pytest.fixture
def async_session() -> AsyncSession:
    session = AsyncMock(spec=AsyncSession)

    execute_result = MagicMock()
    execute_result.scalar_one_or_none.return_value = None
    session.execute.return_value = execute_result

    scalar_result = MagicMock()
    scalar_result.all.return_value = []
    session.scalar.return_value = scalar_result

    session.commit = AsyncMock()
    session.refresh = AsyncMock()

    return session


@pytest.fixture
def app(async_session):
    app = FastAPI()
    app.include_router(links_router)

    app.dependency_overrides[get_async_session] = lambda: async_session

    app.dependency_overrides[get_chat_repository]          = lambda session=async_session: get_chat_repository(session)
    app.dependency_overrides[get_link_repository]          = lambda session=async_session: get_link_repository(session)
    app.dependency_overrides[get_chat_link_repository]     = lambda session=async_session: get_chat_link_repository(session)

    return app


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def repo_mock():
    repo = AsyncMock()
    repo.all_users = AsyncMock()
    repo.list = AsyncMock()
    return repo


@pytest.fixture
def bot_client_mock():
    with patch("scrapper_service.clients.bot_http_client.BotHttpClient") as mock:
        mock.return_value.send_update = AsyncMock()
        yield mock.return_value


@pytest.fixture
def gh_client_mock():
    with patch("scrapper_service.scheduler.GitHubClient") as mock:
        instance = mock.return_value
        instance.last_updated = AsyncMock()
        instance.aclose = AsyncMock()
        yield instance


@pytest.fixture
def so_client_mock():
    with patch("scrapper_service.scheduler.StackOverflowClient") as mock:
        instance = mock.return_value
        instance.last_activity = AsyncMock()
        instance.aclose = AsyncMock()
        yield instance


@pytest.fixture
def scheduler(repo_mock, bot_client_mock, gh_client_mock, so_client_mock):
    from scrapper_service.scheduler import Scheduler

    return Scheduler(bot_client_mock)


@pytest.fixture
def telegram_client_mock() -> MagicMock:
    return MagicMock(spec=TelegramClient)


@pytest.fixture
def async_event_mock() -> AsyncMock:
    mock = AsyncMock(spec=NewMessage.Event)
    mock.chat_id = 12345
    mock.respond = AsyncMock()
    mock.pattern_match = MagicMock()
    return mock


@pytest.fixture
def mock_httpx_client():
    with patch("httpx.AsyncClient", autospec=True) as mock_class:
        mock_instance = mock_class.return_value
        yield mock_instance


@pytest.fixture
def scrapper_http_client(mock_httpx_client):
    client = ScrapperHttpClient()
    client._client = mock_httpx_client
    return client


@pytest.fixture(autouse=True)
def _ensure_event_loop():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    yield
    try:
        loop.close()
    finally:
        asyncio.set_event_loop(None)


@pytest.fixture
def mock_link_repo():
    repo = AsyncMock(spec=LinkRepository)
    return repo


@pytest.fixture
def mock_chat_repo():
    repo = AsyncMock(spec=ChatRepository)
    return repo


@pytest.fixture
def mock_chat_link_repo():
    repo = AsyncMock(spec=ChatLinkRepository)
    return repo
