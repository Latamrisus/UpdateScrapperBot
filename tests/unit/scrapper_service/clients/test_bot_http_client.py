from unittest.mock import MagicMock

import httpx
import pytest

from common.schemas.schemas import LinkUpdate
from scrapper_service.clients.bot_http_client import BotHttpClient


@pytest.mark.asyncio
async def test_send_update_success(mock_httpx_client) -> None:
    client = BotHttpClient()
    update_data = LinkUpdate(
        id=1, url="http://test.com", description="New Update", tg_chat_ids=[123],
    )

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_httpx_client.post.return_value = mock_response

    await client.send_update(update_data)

    mock_httpx_client.post.assert_awaited_once_with(
        "/updates", json=update_data.model_dump(exclude_none=True),
    )
    mock_response.raise_for_status.assert_called_once()


@pytest.mark.asyncio
async def test_send_update_http_status_error(mock_httpx_client) -> None:
    client = BotHttpClient()
    update_data = LinkUpdate(
        id=1, url="http://test.com", description="New Update", tg_chat_ids=[123],
    )

    request_mock = MagicMock()
    response_mock = MagicMock(status_code=500, text="Internal Server Error")
    mock_httpx_client.post.side_effect = httpx.HTTPStatusError(
        "Error", request=request_mock, response=response_mock,
    )

    await client.send_update(update_data)

    mock_httpx_client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_send_update_http_error(mock_httpx_client) -> None:
    client = BotHttpClient()
    update_data = LinkUpdate(
        id=1, url="http://test.com", description="New Update", tg_chat_ids=[123],
    )

    mock_httpx_client.post.side_effect = httpx.ConnectError(
        "Connection failed", request=MagicMock(),
    )

    await client.send_update(update_data)

    mock_httpx_client.post.assert_awaited_once()


@pytest.mark.asyncio
async def test_aclose(mock_httpx_client) -> None:
    client = BotHttpClient()
    await client.aclose()
    mock_httpx_client.aclose.assert_awaited_once()
