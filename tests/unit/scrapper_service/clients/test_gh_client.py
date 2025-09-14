import datetime as dt
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from scrapper_service.clients.gh_client import GitHubClient


REPO_FULL_NAME = "user/repo"


@pytest.mark.asyncio
@patch("scrapper_service.clients.gh_client.httpx.AsyncClient")
async def test_get_updates_success(mock_async_client_class):
    mock_client_instance = AsyncMock()
    mock_async_client_class.return_value = mock_client_instance
    since = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)

    issue_item = {
        "title": "Test Issue",
        "user": {"login": "tester"},
        "created_at": "2024-01-01T12:00:00Z",
        "body": "This is a test issue.",
        "html_url": "http://example.com/issue/1",
    }
    pr_item = {
        "title": "Test PR",
        "user": {"login": "developer"},
        "created_at": "2024-01-02T12:00:00Z",
        "body": "This is a test PR.",
        "html_url": "http://example.com/pr/1",
        "pull_request": {"url": "http://api.github.com/pulls/1"},
    }
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = [issue_item, pr_item]
    mock_client_instance.get.return_value = mock_response

    client = GitHubClient()
    updates = await client.get_updates(REPO_FULL_NAME, since)

    mock_client_instance.get.assert_awaited_once()
    args, kwargs = mock_client_instance.get.call_args
    assert args[0] == f"/repos/{REPO_FULL_NAME}/issues"
    assert kwargs["params"]["since"] == since.isoformat()
    mock_response.raise_for_status.assert_called_once()

    assert len(updates) == 2
    assert updates[0].type == "Issue"
    assert updates[0].title == issue_item["title"]
    assert updates[1].type == "Pull Request"
    assert updates[1].title == pr_item["title"]


@pytest.mark.asyncio
@patch("scrapper_service.clients.gh_client.httpx.AsyncClient")
async def test_get_updates_http_error(mock_async_client_class):
    mock_client_instance = AsyncMock()
    mock_async_client_class.return_value = mock_client_instance

    mock_client_instance.get.side_effect = httpx.HTTPStatusError(
        "Not Found", request=MagicMock(), response=MagicMock(status_code=404)
    )

    client = GitHubClient()
    since = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
    updates = await client.get_updates(REPO_FULL_NAME, since)

    assert updates == []


@pytest.mark.asyncio
@patch("scrapper_service.clients.gh_client.httpx.AsyncClient")
async def test_get_updates_generic_exception(mock_async_client_class):
    mock_client_instance = AsyncMock()
    mock_async_client_class.return_value = mock_client_instance
    mock_client_instance.get.side_effect = Exception("Something bad happened")

    client = GitHubClient()
    since = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
    updates = await client.get_updates(REPO_FULL_NAME, since)

    assert updates == []


@pytest.mark.asyncio
@patch("scrapper_service.clients.gh_client.httpx.AsyncClient")
async def test_aclose(mock_async_client_class):
    mock_client_instance = AsyncMock()
    mock_async_client_class.return_value = mock_client_instance
    client = GitHubClient()
    await client.aclose()
    mock_client_instance.aclose.assert_awaited_once()
