from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from common.models.link_schema import LinkSchema
from scrapper_service.models.models import Chat, Link
from scrapper_service.repositories import OrmLinkRepository


@pytest.mark.asyncio
async def test_remove_link_chat_not_found():
    mock_session = AsyncMock(spec=AsyncSession)
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = mock_result

    repo = OrmLinkRepository(mock_session)
    removed, link = await repo.remove(chat_id=42, url="http://example.com")

    assert removed is False
    assert link is None

    mock_session.execute.assert_awaited_once()
    mock_session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_remove_link_exists_but_url_not_in_links():
    mock_session = AsyncMock(spec=AsyncSession)
    existing_link = Link(url="http://other.com", tags=["t"], filters=["f"], last_scanned_at=None)
    chat = Chat(id=42)
    chat.links = [existing_link]

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = chat
    mock_session.execute.return_value = mock_result

    repo = OrmLinkRepository(mock_session)
    removed, link = await repo.remove(chat_id=42, url="http://example.com")

    assert removed is False
    assert link is None

    mock_session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_remove_link_success():
    mock_session = AsyncMock(spec=AsyncSession)
    now = datetime.utcnow()
    to_remove = Link(url="http://example.com", tags=["tag1"], filters=["filter1"], last_scanned_at=now)
    chat = Chat(id=42)
    chat.links = [to_remove]

    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = chat
    mock_session.execute.return_value = mock_result

    repo = OrmLinkRepository(mock_session)
    removed, schema = await repo.remove(chat_id=42, url="http://example.com")

    assert removed is True
    assert isinstance(schema, LinkSchema)
    assert schema.url == "http://example.com"
    assert schema.tags == ["tag1"]
    assert schema.filters == ["filter1"]
    assert schema.last_updated == now

    mock_session.commit.assert_awaited_once()