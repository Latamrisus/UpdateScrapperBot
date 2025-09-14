import json
from typing import Callable, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
import redis.asyncio as redis
from testcontainers.redis import RedisContainer

from bot_service.fsm import DATA_KEY, STATE_KEY, FSMStorage, State
from bot_service.telegram.commands import register_handlers
from common.schemas.schemas import LinkResponse


@pytest_asyncio.fixture(scope="session")
def redis_container():
    with RedisContainer("redis:7-alpine") as r:
        yield r


@pytest_asyncio.fixture()
async def redis_client(redis_container):
    host = redis_container.get_container_host_ip()
    port = redis_container.get_exposed_port(6379)
    client = redis.from_url(f"redis://{host}:{port}", decode_responses=True)
    await client.flushall()
    yield client
    await client.aclose()


@pytest.fixture
def fsm_storage():
    return FSMStorage()


@pytest.fixture
def mock_scrapper_client():
    return AsyncMock()


@pytest.fixture
def registered_handlers(fsm_storage, mock_scrapper_client):
    client = MagicMock()
    handlers = []

    def on_mock(event_filter):
        def decorator(handler_func):
            handlers.append({"filter": event_filter, "handler": handler_func})
            return handler_func
        return decorator

    client.on = on_mock
    with patch("bot_service.telegram.commands.redis_client", new_callable=AsyncMock):
        register_handlers(client, fsm_storage, mock_scrapper_client)
    return handlers


def get_handler_for_command(command: str, handlers: list) -> Optional[Callable]:
    for h in handlers:
        event_filter = h['filter']
        if hasattr(event_filter, 'pattern') and event_filter.pattern:
            if event_filter.pattern(command):
                return h['handler']
    return None


def get_generic_handler(handlers: list) -> Optional[Callable]:
    for h in handlers:
        event_filter = h['filter']
        if not hasattr(event_filter, 'pattern') or not event_filter.pattern:
            return h['handler']
    return None


@pytest.mark.asyncio
async def test_list_command_cache_read_through(
    redis_client, registered_handlers, mock_scrapper_client
):
    chat_id = 123
    test_links = [LinkResponse(id=1, url="https://example.com")]
    mock_scrapper_client.list_links.return_value = test_links

    event = AsyncMock()
    event.chat_id = chat_id
    
    with patch("bot_service.telegram.commands.redis_client", redis_client), \
         patch("bot_service.telegram.commands.app_settings.use_redis", True):
        list_handler = get_handler_for_command("/list", registered_handlers)
        assert list_handler is not None

        await list_handler(event)
        mock_scrapper_client.list_links.assert_awaited_once_with(chat_id)
        event.respond.assert_awaited_once_with("Ваши ссылки:\n• https://example.com")
        assert await redis_client.get(f"list_cache:{chat_id}") is not None
        
        mock_scrapper_client.list_links.reset_mock()
        event.respond.reset_mock()
        await list_handler(event)
        mock_scrapper_client.list_links.assert_not_awaited()
        event.respond.assert_awaited_once_with("Ваши ссылки:\n• https://example.com")


@pytest.mark.asyncio
async def test_untrack_command_invalidates_cache(
    redis_client, registered_handlers, fsm_storage, mock_scrapper_client
):
    chat_id = 456
    link_to_untrack = "https://example.com/untrack"
    cache_key = f"list_cache:{chat_id}"

    await redis_client.set(cache_key, json.dumps([{"id": 1, "url": link_to_untrack}]))
    assert await redis_client.exists(cache_key)

    mock_scrapper_client.remove_link.return_value = (True, LinkResponse(id=1, url=link_to_untrack))
    mock_scrapper_client.list_links.return_value = [LinkResponse(id=1, url=link_to_untrack)]

    event = MagicMock()
    event.respond = AsyncMock()
    event.chat_id = chat_id
    event.pattern_match.group.return_value = link_to_untrack
    
    with patch("bot_service.telegram.commands.redis_client", redis_client), \
         patch("bot_service.telegram.commands.app_settings.use_redis", True):
        untrack_handler = get_handler_for_command("/untrack", registered_handlers)
        assert untrack_handler is not None
        await untrack_handler(event)
    
    mock_scrapper_client.remove_link.assert_awaited_once_with(chat_id, link_to_untrack)
    assert not await redis_client.exists(cache_key)


@pytest.mark.asyncio
async def test_track_command_invalidates_cache(
    redis_client, registered_handlers, fsm_storage, mock_scrapper_client
):
    chat_id = 789
    link_to_track = "https://example.com/track"
    cache_key = f"list_cache:{chat_id}"

    await redis_client.set(cache_key, json.dumps([{"id": 1, "url": "http://some.other.link"}]))
    assert await redis_client.exists(cache_key)

    mock_scrapper_client.add_link.return_value = LinkResponse(id=2, url=link_to_track)
    mock_scrapper_client.list_links.return_value = []
    
    with patch("bot_service.telegram.commands.redis_client", redis_client), \
         patch("bot_service.telegram.commands.app_settings.use_redis", True):
        generic_handler = get_generic_handler(registered_handlers)
        assert generic_handler is not None
        
        fsm_storage[chat_id][STATE_KEY] = State.WAIT_FILTERS
        fsm_storage[chat_id][DATA_KEY] = {"url": link_to_track, "tags": ["test"]}
        
        event = AsyncMock()
        event.chat_id = chat_id
        event.raw_text = "-"
        event.text = "-"

        await generic_handler(event)

    mock_scrapper_client.add_link.assert_awaited_once()
    assert not await redis_client.exists(cache_key)
