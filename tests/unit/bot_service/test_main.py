from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from telethon.errors.rpcerrorlist import ApiIdInvalidError

from bot_service.main import default_lifespan, validation_exception_handler


@pytest.mark.asyncio
async def test_validation_exception_handler() -> None:
    with (
        patch("bot_service.main.logger") as mock_logger,
        patch(
            "bot_service.main.request_validation_exception_handler", new_callable=AsyncMock,
        ) as mock_rv_handler,
    ):
        mock_request = MagicMock()
        mock_exc = RequestValidationError(errors=[])

        await validation_exception_handler(mock_request, mock_exc)

        mock_logger.exception.assert_called_once_with("Invalid request data: %s", mock_exc)
        mock_rv_handler.assert_awaited_once_with(mock_request, mock_exc)


@pytest.mark.asyncio
async def test_default_lifespan_success() -> None:
    mock_app = FastAPI()
    mock_loop = MagicMock()
    mock_loop.shutdown_default_executor = AsyncMock()

    mock_client_context = AsyncMock()
    mock_client_instance = AsyncMock()
    mock_client_context.__aenter__.return_value = mock_client_instance

    with (
        patch("asyncio.get_event_loop", return_value=mock_loop),
        patch("bot_service.main.client", mock_client_context),
    ):
        async with default_lifespan(mock_app):
            pass

        mock_loop.set_default_executor.assert_called_once()
        mock_client_context.__aenter__.assert_awaited_once()
        assert mock_app.client == mock_client_instance
        mock_client_context.__aexit__.assert_awaited_once()
        mock_loop.shutdown_default_executor.assert_awaited_once()


@pytest.mark.asyncio
async def test_default_lifespan_api_id_invalid() -> None:
    mock_app = FastAPI()
    mock_loop = MagicMock()
    mock_loop.shutdown_default_executor = AsyncMock()

    mock_client_context = AsyncMock()
    mock_client_context.__aenter__.side_effect = ApiIdInvalidError(request=MagicMock())

    with (
        patch("asyncio.get_event_loop", return_value=mock_loop),
        patch("bot_service.main.client", mock_client_context),
        patch("bot_service.main.logger") as mock_logger,
    ):
        async with default_lifespan(mock_app):
            pass

        mock_logger.info.assert_called_once_with("Working without telegram client inside.")
        assert not hasattr(mock_app, "client")
        mock_loop.shutdown_default_executor.assert_awaited_once()
