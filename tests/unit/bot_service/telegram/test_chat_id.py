from unittest.mock import patch

import pytest

from bot_service.telegram.chat_id import register_chat_id_handler


@pytest.mark.asyncio
async def test_chat_id_handler(telegram_client_mock, async_event_mock) -> None:
    handler = None

    def on_decorator(event_builder):
        def decorator(func):
            nonlocal handler
            handler = func
            return func

        return decorator

    telegram_client_mock.on.side_effect = on_decorator

    with patch("bot_service.telegram.chat_id.logger") as mock_logger:
        register_chat_id_handler(telegram_client_mock)
        await handler(async_event_mock)

        async_event_mock.respond.assert_awaited_once_with(
            f"Ваш chat_id → **{async_event_mock.chat_id}**",
        )
        mock_logger.info.assert_called_once_with(
            "cmd_chat_id", extra={"extra": {"chat_id": async_event_mock.chat_id}},
        )
