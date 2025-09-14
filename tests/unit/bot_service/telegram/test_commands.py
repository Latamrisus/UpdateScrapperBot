from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from telethon import events

from bot_service.fsm import DATA_KEY, STATE_KEY, FSMStorage, State
from bot_service.telegram.commands import (
    _link_exists,
    _link_is_valid,
    register_handlers,
)
from common.exceptions import ScrapperApiError, ScrapperClientError
from common.schemas.schemas import LinkResponse


@pytest.fixture
def scrapper_http_client_mock():
    with patch("bot_service.clients.scrapper_http_client.ScrapperHttpClient") as mock:
        instance = mock.return_value
        instance.list_links = AsyncMock()
        instance.remove_link = AsyncMock()
        instance.add_link = AsyncMock()
        instance.register_chat = AsyncMock()
        instance.unregister_chat = AsyncMock()
        yield instance


@pytest.fixture
def fsm_storage():
    return FSMStorage()


@pytest.fixture
def event_mock():
    mock = AsyncMock(spec=events.NewMessage.Event)
    mock.chat_id = 12345
    mock.respond = AsyncMock()
    mock.pattern_match = MagicMock()
    return mock


@pytest.fixture
def client_mock():
    return MagicMock()


@pytest.fixture
def registered_handlers(client_mock, fsm_storage, scrapper_http_client_mock):
    handlers = {}

    def on_decorator(event_builder):
        def decorator(func):
            pattern = "generic"
            if (
                hasattr(event_builder, "pattern")
                and event_builder.pattern
                and hasattr(event_builder.pattern, "__self__")
            ):
                pattern = event_builder.pattern.__self__.pattern
            handlers[pattern] = func
            return func

        return decorator

    client_mock.on.side_effect = on_decorator

    register_handlers(client_mock, fsm_storage, scrapper_http_client_mock)

    return handlers


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://example.com", True),
        ("https://example.com", True),
        ("ftp://example.com", False),
        ("example.com", False),
        ("http//example.com", False),
        ("https:example.com", False),
    ],
)
def test_link_is_valid(url, expected) -> None:
    assert _link_is_valid(url) is expected


@pytest.mark.asyncio
async def test_unknown_command(registered_handlers, event_mock, fsm_storage) -> None:
    handler = registered_handlers["generic"]
    event_mock.raw_text = "/unknown_command"
    fsm_storage[event_mock.chat_id][STATE_KEY] = State.IDLE

    await handler(event_mock)

    event_mock.respond.assert_called_once_with(
        "Неизвестная команда. Используйте /help, чтобы увидеть список доступных.",
    )


@pytest.mark.asyncio
async def test_list_empty(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/list$"]
    scrapper_http_client_mock.list_links.return_value = []

    await handler(event_mock)

    event_mock.respond.assert_called_once_with("Список пуст")
    scrapper_http_client_mock.list_links.assert_called_once_with(event_mock.chat_id)


@pytest.mark.asyncio
async def test_list_not_empty(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/list$"]
    links = [
        LinkResponse(id=1, url="http://a.com"),
        LinkResponse(id=2, url="http://b.com"),
    ]
    scrapper_http_client_mock.list_links.return_value = links

    await handler(event_mock)

    expected_response = "Ваши ссылки:\n• http://a.com\n• http://b.com"
    event_mock.respond.assert_called_once_with(expected_response)


@pytest.mark.asyncio
async def test_untrack_success(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/untrack(?:\s+(?P<link>\S+))?$"]
    link_to_remove = "http://a.com"
    event_mock.pattern_match.group.return_value = link_to_remove
    scrapper_http_client_mock.remove_link.return_value = None
    scrapper_http_client_mock.list_links.return_value = [LinkResponse(id=1, url=link_to_remove)]

    await handler(event_mock)

    event_mock.respond.assert_called_once_with("Убрано ✅")
    scrapper_http_client_mock.remove_link.assert_called_once_with(event_mock.chat_id, link_to_remove)


@pytest.mark.asyncio
async def test_track_success_flow(
    registered_handlers, event_mock, fsm_storage, scrapper_http_client_mock,
) -> None:
    track_handler = registered_handlers[r"^/track(?:\s+(?P<link>\S+))?$"]
    generic_handler = registered_handlers["generic"]
    event_mock.pattern_match.group.return_value = None
    scrapper_http_client_mock.list_links.return_value = []
    scrapper_http_client_mock.add_link.return_value = None

    with pytest.raises(events.StopPropagation):
        await track_handler(event_mock)
    event_mock.respond.assert_called_with("Отправьте ссылку для отслеживания")
    assert fsm_storage[event_mock.chat_id][STATE_KEY] == State.WAIT_LINK

    event_mock.raw_text = "http://new-link.com"
    await generic_handler(event_mock)
    event_mock.respond.assert_called_with("Введите теги через пробел (или «-»)")
    assert fsm_storage[event_mock.chat_id][STATE_KEY] == State.WAIT_TAGS
    assert fsm_storage[event_mock.chat_id][DATA_KEY]["url"] == "http://new-link.com"

    event_mock.raw_text = "tag1 tag2"
    await generic_handler(event_mock)
    event_mock.respond.assert_called_with("Настройте фильтры (user:<name> type:<comment>) или «-»")
    assert fsm_storage[event_mock.chat_id][STATE_KEY] == State.WAIT_FILTERS
    assert fsm_storage[event_mock.chat_id][DATA_KEY]["tags"] == ["tag1", "tag2"]

    event_mock.raw_text = "user:test"
    await generic_handler(event_mock)
    scrapper_http_client_mock.add_link.assert_called_once_with(
        chat_id=event_mock.chat_id,
        link="http://new-link.com",
        tags=["tag1", "tag2"],
        filters=["user:test"],
    )
    event_mock.respond.assert_called_with("Добавлено ✅")
    assert fsm_storage[event_mock.chat_id][STATE_KEY] == State.IDLE
    assert not fsm_storage[event_mock.chat_id][DATA_KEY]


@pytest.mark.asyncio
async def test_add_duplicate_link(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    track_handler = registered_handlers[r"^/track(?:\s+(?P<link>\S+))?$"]
    link = "http://duplicate.com"
    event_mock.pattern_match.group.return_value = link
    scrapper_http_client_mock.list_links.return_value = [LinkResponse(id=1, url=link)]
    scrapper_http_client_mock.add_link.return_value = None

    with pytest.raises(events.StopPropagation):
        await track_handler(event_mock)

    event_mock.respond.assert_called_with("Ссылка уже отслеживается")


@pytest.mark.asyncio
async def test_link_exists_true(scrapper_http_client_mock) -> None:
    scrapper_http_client_mock.list_links.return_value = [LinkResponse(id=1, url="http://exists.com")]
    assert await _link_exists(scrapper_http_client_mock, 123, "http://exists.com") is True


@pytest.mark.asyncio
async def test_link_exists_false(scrapper_http_client_mock) -> None:
    scrapper_http_client_mock.list_links.return_value = []
    assert await _link_exists(scrapper_http_client_mock, 123, "http://does-not-exist.com") is False


@pytest.mark.asyncio
async def test_link_exists_api_error(scrapper_http_client_mock) -> None:
    scrapper_http_client_mock.list_links.side_effect = ScrapperClientError("API down")
    assert await _link_exists(scrapper_http_client_mock, 123, "http://any.com") is False


@pytest.mark.asyncio
async def test_start_success(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/start$"]
    await handler(event_mock)
    scrapper_http_client_mock.register_chat.assert_awaited_once_with(event_mock.chat_id)
    event_mock.respond.assert_awaited_once_with("Привет! Я бот-агрегатор. Команды: /help")


@pytest.mark.asyncio
async def test_start_already_registered(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/start$"]
    scrapper_http_client_mock.register_chat.side_effect = ScrapperApiError(MagicMock())
    await handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Привет! Я бот-агрегатор. Команды: /help")


@pytest.mark.asyncio
async def test_start_generic_error(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/start$"]
    scrapper_http_client_mock.register_chat.side_effect = Exception("Some error")
    await handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Не удалось зарегистрировать чат 😔")


@pytest.mark.asyncio
async def test_help_command(registered_handlers, event_mock) -> None:
    handler = registered_handlers[r"^/help$"]
    await handler(event_mock)
    expected_text = (
        "/track [ссылка] – начать отслеживать\n"
        "/untrack <ссылка> – перестать отслеживать\n"
        "/list – ваши ссылки\n"
        "/chat_id – узнать id чата\n"
        "/cancel – отменить текущую команду"
    )
    event_mock.respond.assert_awaited_once_with(expected_text)


@pytest.mark.asyncio
async def test_list_command_error(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/list$"]
    scrapper_http_client_mock.list_links.side_effect = Exception("DB error")
    await handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Не удалось получить список ссылок 😔")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("link_input", "response"),
    [
        (None, "Укажите ссылку после /untrack"),
        (" ", "Укажите ссылку после /untrack"),
        ("not-a-link", "Не похоже на ссылку, попробуйте снова"),
    ],
)
async def test_untrack_invalid_input(registered_handlers, event_mock, link_input, response) -> None:
    handler = registered_handlers[r"^/untrack(?:\s+(?P<link>\S+))?$"]
    event_mock.pattern_match.group.return_value = link_input
    await handler(event_mock)
    event_mock.respond.assert_awaited_once_with(response)


@pytest.mark.asyncio
async def test_untrack_not_found(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/untrack(?:\s+(?P<link>\S+))?$"]
    event_mock.pattern_match.group.return_value = "http://not-tracked.com"
    scrapper_http_client_mock.remove_link.side_effect = ScrapperApiError(MagicMock())
    await handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Эта ссылка не отслеживается")


@pytest.mark.asyncio
async def test_untrack_generic_error(registered_handlers, event_mock, scrapper_http_client_mock) -> None:
    handler = registered_handlers[r"^/untrack(?:\s+(?P<link>\S+))?$"]
    event_mock.pattern_match.group.return_value = "http://tracked.com"
    scrapper_http_client_mock.remove_link.side_effect = Exception("Some error")
    await handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Эта ссылка не отслеживается")


@pytest.mark.asyncio
async def test_track_invalid_link_in_command(registered_handlers, event_mock) -> None:
    handler = registered_handlers[r"^/track(?:\s+(?P<link>\S+))?$"]
    event_mock.pattern_match.group.return_value = "invalid-link"
    with pytest.raises(events.StopPropagation):
        await handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Не похоже на ссылку, попробуйте снова")


@pytest.mark.asyncio
async def test_cancel_command(registered_handlers, event_mock, fsm_storage) -> None:
    generic_handler = registered_handlers["generic"]
    fsm_storage[event_mock.chat_id][STATE_KEY] = State.WAIT_LINK
    event_mock.raw_text = "/cancel"

    await generic_handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Команда отменена")
    assert fsm_storage[event_mock.chat_id][STATE_KEY] == State.IDLE


@pytest.mark.asyncio
async def test_generic_wait_link_invalid(registered_handlers, event_mock, fsm_storage) -> None:
    generic_handler = registered_handlers["generic"]
    fsm_storage[event_mock.chat_id][STATE_KEY] = State.WAIT_LINK
    event_mock.raw_text = "not-a-link"
    await generic_handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Не похоже на ссылку, попробуйте снова")


@pytest.mark.asyncio
async def test_generic_wait_link_duplicate(
    registered_handlers, event_mock, fsm_storage, scrapper_http_client_mock,
) -> None:
    generic_handler = registered_handlers["generic"]
    fsm_storage[event_mock.chat_id][STATE_KEY] = State.WAIT_LINK
    link = "http://exists.com"
    scrapper_http_client_mock.list_links.return_value = [LinkResponse(id=1, url=link)]
    event_mock.raw_text = link
    await generic_handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Ссылка уже отслеживается")
    assert fsm_storage[event_mock.chat_id][STATE_KEY] == State.IDLE


@pytest.mark.asyncio
async def test_generic_wait_filters_api_error(
    registered_handlers, event_mock, fsm_storage, scrapper_http_client_mock,
) -> None:
    generic_handler = registered_handlers["generic"]
    fsm_storage[event_mock.chat_id][STATE_KEY] = State.WAIT_FILTERS
    fsm_storage[event_mock.chat_id][DATA_KEY] = {"url": "http://a.com"}
    scrapper_http_client_mock.add_link.side_effect = ScrapperApiError(MagicMock())
    event_mock.raw_text = "-"
    await generic_handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Ссылка уже отслеживается")


@pytest.mark.asyncio
async def test_generic_wait_filters_generic_error(
    registered_handlers, event_mock, fsm_storage, scrapper_http_client_mock,
) -> None:
    generic_handler = registered_handlers["generic"]
    fsm_storage[event_mock.chat_id][STATE_KEY] = State.WAIT_FILTERS
    fsm_storage[event_mock.chat_id][DATA_KEY] = {"url": "http://a.com"}
    scrapper_http_client_mock.add_link.side_effect = Exception("Some error")
    event_mock.raw_text = "-"
    await generic_handler(event_mock)
    event_mock.respond.assert_awaited_once_with("Не удалось добавить ссылку")
