import datetime as dt
from unittest.mock import MagicMock

import httpx
import pytest

from scrapper_service.clients.so_client import SOUpdate, StackOverflowClient


QUESTION_ID = 12345
SINCE = dt.datetime(2023, 1, 1, tzinfo=dt.timezone.utc)
FROM_DATE_TS = int(SINCE.timestamp())


def create_mock_response(status_code: int, json_data: dict | None) -> MagicMock:
    mock_response = MagicMock()
    mock_response.status_code = status_code
    mock_response.raise_for_status = MagicMock()
    if status_code >= 400:
        mock_response.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Error", request=MagicMock(), response=MagicMock(status_code=status_code)
        )
    mock_response.json.return_value = json_data
    return mock_response


@pytest.mark.asyncio
async def test_get_updates_success(mock_httpx_client) -> None:
    question_title = "Test Question"
    question_response = create_mock_response(200, {"items": [{"title": question_title}]})

    answer_item = {
        "owner": {"display_name": "Answerer"},
        "creation_date": FROM_DATE_TS + 10,
        "body_markdown": "This is an answer.",
        "link": "http://stackoverflow.com/a/1",
    }
    answers_response = create_mock_response(200, {"items": [answer_item]})

    comment_item = {
        "owner": {"display_name": "Commenter"},
        "creation_date": FROM_DATE_TS + 20,
        "body_markdown": "This is a comment.",
        "link": "http://stackoverflow.com/c/2",
    }
    comments_response = create_mock_response(200, {"items": [comment_item]})

    mock_httpx_client.get.side_effect = [
        question_response,
        answers_response,
        comments_response,
    ]

    client = StackOverflowClient()

    updates = await client.get_updates(QUESTION_ID, SINCE)

    assert len(updates) == 2

    answer_update = updates[0]
    assert isinstance(answer_update, SOUpdate)
    assert answer_update.question_title == question_title
    assert answer_update.user == "Answerer"
    assert answer_update.created_at == dt.datetime.fromtimestamp(FROM_DATE_TS + 10, tz=dt.timezone.utc)
    assert answer_update.body == "This is an answer."
    assert answer_update.url == "http://stackoverflow.com/a/1"
    assert answer_update.type == "Answer"

    comment_update = updates[1]
    assert isinstance(comment_update, SOUpdate)
    assert comment_update.question_title == question_title
    assert comment_update.user == "Commenter"
    assert comment_update.created_at == dt.datetime.fromtimestamp(FROM_DATE_TS + 20, tz=dt.timezone.utc)
    assert comment_update.body == "This is a comment."
    assert comment_update.url == "http://stackoverflow.com/c/2"
    assert comment_update.type == "Comment"

    assert mock_httpx_client.get.call_count == 3


@pytest.mark.asyncio
async def test_get_updates_no_new_activity(mock_httpx_client) -> None:
    question_title = "Test Question"
    question_response = create_mock_response(200, {"items": [{"title": question_title}]})
    answers_response = create_mock_response(200, {"items": []})
    comments_response = create_mock_response(200, {"items": []})

    mock_httpx_client.get.side_effect = [
        question_response,
        answers_response,
        comments_response,
    ]

    client = StackOverflowClient()

    updates = await client.get_updates(QUESTION_ID, SINCE)

    assert updates == []
    assert mock_httpx_client.get.call_count == 3


@pytest.mark.asyncio
async def test_get_updates_question_request_fails(mock_httpx_client) -> None:
    question_response = create_mock_response(404, None)
    mock_httpx_client.get.return_value = question_response

    client = StackOverflowClient()

    updates = await client.get_updates(QUESTION_ID, SINCE)

    assert updates == []
    mock_httpx_client.get.assert_called_once()


@pytest.mark.asyncio
async def test_get_updates_answers_request_fails(mock_httpx_client) -> None:
    question_title = "Test Question"
    question_response = create_mock_response(200, {"items": [{"title": question_title}]})
    answers_response = create_mock_response(500, None)

    comment_item = {
        "owner": {"display_name": "Commenter"},
        "creation_date": FROM_DATE_TS + 20,
        "body_markdown": "This is a comment.",
        "link": "http://stackoverflow.com/c/2",
    }
    comments_response = create_mock_response(200, {"items": [comment_item]})

    mock_httpx_client.get.side_effect = [
        question_response,
        answers_response,
        comments_response,
    ]

    client = StackOverflowClient()

    updates = await client.get_updates(QUESTION_ID, SINCE)

    assert len(updates) == 1
    comment_update = updates[0]
    assert comment_update.type == "Comment"
    assert mock_httpx_client.get.call_count == 3


@pytest.mark.asyncio
async def test_get_updates_comments_request_fails(mock_httpx_client) -> None:
    question_title = "Test Question"
    question_response = create_mock_response(200, {"items": [{"title": question_title}]})

    answer_item = {
        "owner": {"display_name": "Answerer"},
        "creation_date": FROM_DATE_TS + 10,
        "body_markdown": "This is an answer.",
        "link": "http://stackoverflow.com/a/1",
    }
    answers_response = create_mock_response(200, {"items": [answer_item]})

    comments_response = create_mock_response(500, None)

    mock_httpx_client.get.side_effect = [
        question_response,
        answers_response,
        comments_response,
    ]

    client = StackOverflowClient()

    updates = await client.get_updates(QUESTION_ID, SINCE)

    assert len(updates) == 1
    answer_update = updates[0]
    assert answer_update.type == "Answer"
    assert mock_httpx_client.get.call_count == 3


@pytest.mark.asyncio
async def test_aclose(mock_httpx_client) -> None:
    client = StackOverflowClient()
    await client.aclose()
    mock_httpx_client.aclose.assert_awaited_once()
