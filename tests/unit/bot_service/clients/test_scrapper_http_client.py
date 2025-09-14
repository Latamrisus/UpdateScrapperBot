from unittest.mock import MagicMock

import httpx
import pytest

from common.exceptions import ScrapperApiError, ScrapperClientError, ScrapperHTTPError
from common.schemas.schemas import ApiErrorResponse, LinkResponse, ListLinksResponse


@pytest.mark.asyncio
async def test_register_chat_success(scrapper_http_client, mock_httpx_client) -> None:
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.is_success = True
    mock_response.content = b""
    mock_httpx_client.request.return_value = mock_response

    await scrapper_http_client.register_chat(123)

    mock_httpx_client.request.assert_awaited_once_with(
        "POST", "/tg-chat/123", headers={"Tg-Chat-Id": "123"},
    )


@pytest.mark.asyncio
async def test_list_links_success(scrapper_http_client, mock_httpx_client) -> None:
    links_data = {"links": [{"id": 1, "url": "http://a.com"}], "size": 1}
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.is_success = True
    mock_response.json.return_value = links_data
    mock_response.content = b'{"links": [], "size": 0}'
    mock_httpx_client.request.return_value = mock_response

    result = await scrapper_http_client.list_links(123)

    mock_httpx_client.request.assert_awaited_once_with(
        "GET", "/links", headers={"Tg-Chat-Id": "123"},
    )
    assert result == ListLinksResponse.parse_obj(links_data).links


@pytest.mark.asyncio
async def test_list_links_validation_error(scrapper_http_client, mock_httpx_client) -> None:
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.is_success = True
    mock_response.json.return_value = {"invalid": "schema"}
    mock_response.content = b'{"invalid": "schema"}'
    mock_httpx_client.request.return_value = mock_response

    with pytest.raises(ScrapperClientError, match="Invalid ListLinksResponse schema"):
        await scrapper_http_client.list_links(123)


@pytest.mark.asyncio
async def test_add_link_success(scrapper_http_client, mock_httpx_client) -> None:
    link_data = {"id": 1, "url": "http://a.com"}
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.is_success = True
    mock_response.json.return_value = link_data
    mock_response.content = b'{"id": 1, "url": "http://a.com"}'
    mock_httpx_client.request.return_value = mock_response

    result = await scrapper_http_client.add_link(123, "http://a.com")

    assert result == LinkResponse.parse_obj(link_data)


@pytest.mark.asyncio
async def test_remove_link_success(scrapper_http_client, mock_httpx_client) -> None:
    link_data = {"id": 1, "url": "http://a.com"}
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.is_success = True
    mock_response.json.return_value = link_data
    mock_response.content = b'{"id": 1, "url": "http://a.com"}'
    mock_httpx_client.request.return_value = mock_response

    result = await scrapper_http_client.remove_link(123, "http://a.com")
    assert result == LinkResponse.parse_obj(link_data)


@pytest.mark.asyncio
async def test_api_error_raised(scrapper_http_client, mock_httpx_client) -> None:
    error_data = {
        "description": "Chat not found",
        "code": "404",
        "exception_name": "TestException",
        "exception_message": "Test message",
        "stacktrace": [],
    }
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.is_success = False
    mock_response.status_code = 404
    mock_response.json.return_value = error_data
    mock_response.headers = {"content-type": "application/json"}
    mock_httpx_client.request.return_value = mock_response

    with pytest.raises(ScrapperApiError) as exc_info:
        await scrapper_http_client.register_chat(123)
    assert exc_info.value.error == ApiErrorResponse.parse_obj(error_data)


@pytest.mark.asyncio
async def test_http_error_raised(scrapper_http_client, mock_httpx_client) -> None:
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.is_success = False
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"
    mock_response.headers = {"content-type": "text/plain"}
    mock_httpx_client.request.return_value = mock_response

    with pytest.raises(ScrapperHTTPError) as exc_info:
        await scrapper_http_client.register_chat(123)
    assert exc_info.value.status_code == 500
    assert exc_info.value.body == "Internal Server Error"


@pytest.mark.asyncio
async def test_network_error_raised(scrapper_http_client, mock_httpx_client) -> None:
    mock_httpx_client.request.side_effect = httpx.ConnectError("Connection failed")
    with pytest.raises(ScrapperClientError, match="Network error"):
        await scrapper_http_client.register_chat(123)


@pytest.mark.asyncio
async def test_aclose(scrapper_http_client, mock_httpx_client) -> None:
    await scrapper_http_client.aclose()
    mock_httpx_client.aclose.assert_awaited_once()
