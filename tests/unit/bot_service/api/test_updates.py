from unittest.mock import AsyncMock, call

import pytest

from bot_service.api.updates import push_update
from common.schemas.schemas import LinkUpdate


@pytest.mark.asyncio
async def test_push_update_sends_messages() -> None:
    client_mock = AsyncMock()
    client_mock.send_message = AsyncMock()

    update = LinkUpdate(
        id=1,
        url="http://example.com",
        description="A new update",
        tg_chat_ids=[123, 456],
    )

    await push_update(update, client_mock)

    expected_message = f"📢 Обновление: {update.description}\n"
    calls = [
        call(123, expected_message),
        call(456, expected_message),
    ]
    client_mock.send_message.assert_has_calls(calls, any_order=True)
    assert client_mock.send_message.call_count == 2


@pytest.mark.asyncio
async def test_push_update_no_description() -> None:
    client_mock = AsyncMock()
    client_mock.send_message = AsyncMock()

    update = LinkUpdate(
        id=1,
        url="http://example.com",
        description=None,
        tg_chat_ids=[123],
    )

    await push_update(update, client_mock)

    expected_message = f"📢 Обновление: \n"
    client_mock.send_message.assert_called_once_with(123, expected_message)


@pytest.mark.asyncio
async def test_push_update_empty_chat_ids() -> None:
    client_mock = AsyncMock()
    client_mock.send_message = AsyncMock()

    update = LinkUpdate(
        id=1,
        url="http://example.com",
        description="A new update",
        tg_chat_ids=[],
    )

    await push_update(update, client_mock)

    client_mock.send_message.assert_not_called()
