from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException, status

from scrapper_service.api.tg_chat import delete_chat, register_chat


CHAT_ID = 12345


@pytest.mark.asyncio
async def test_register_chat_new(mock_chat_repo, async_session):
    mock_chat_repo.has_chat = AsyncMock(return_value=False)
    mock_chat_repo.register_chat = AsyncMock()

    with patch("scrapper_service.api.tg_chat.get_chat_repository", return_value=mock_chat_repo):
        await register_chat(id=CHAT_ID, session=async_session)

    mock_chat_repo.has_chat.assert_awaited_once_with(CHAT_ID)
    mock_chat_repo.register_chat.assert_awaited_once_with(CHAT_ID)


@pytest.mark.asyncio
async def test_register_chat_existing(mock_chat_repo, async_session):
    mock_chat_repo.has_chat = AsyncMock(return_value=True)
    mock_chat_repo.register_chat = AsyncMock()

    with patch("scrapper_service.api.tg_chat.get_chat_repository", return_value=mock_chat_repo):
        await register_chat(id=CHAT_ID, session=async_session)

    mock_chat_repo.has_chat.assert_awaited_once_with(CHAT_ID)
    mock_chat_repo.register_chat.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_chat_success(mock_chat_repo, async_session):
    mock_chat_repo.has_chat = AsyncMock(return_value=True)
    mock_chat_repo.delete_chat = AsyncMock()

    with patch("scrapper_service.api.tg_chat.get_chat_repository", return_value=mock_chat_repo):
        await delete_chat(id=CHAT_ID, session=async_session)

    mock_chat_repo.has_chat.assert_awaited_once_with(CHAT_ID)
    mock_chat_repo.delete_chat.assert_awaited_once_with(CHAT_ID)


@pytest.mark.asyncio
async def test_delete_chat_not_found(mock_chat_repo, async_session):
    mock_chat_repo.has_chat = AsyncMock(return_value=False)
    mock_chat_repo.delete_chat = AsyncMock()

    with patch("scrapper_service.api.tg_chat.get_chat_repository", return_value=mock_chat_repo):
        with pytest.raises(HTTPException) as exc_info:
            await delete_chat(id=CHAT_ID, session=async_session)

    assert exc_info.value.status_code == status.HTTP_404_NOT_FOUND
    assert exc_info.value.detail["description"] == "Чат не существует"
    mock_chat_repo.has_chat.assert_awaited_once_with(CHAT_ID)
    mock_chat_repo.delete_chat.assert_not_awaited()
