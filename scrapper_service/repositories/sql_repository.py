from typing import Any, Iterable

from sqlalchemy import CursorResult, text
from sqlalchemy.ext.asyncio import AsyncSession

from common.models.link_schema import LinkSchema
from scrapper_service.repositories.base import (
    ChatLinkRepository,
    ChatRepository,
    LinkRepository,
)


class SqlLinkRepository(LinkRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, chat_id: int, link_data: LinkSchema) -> LinkSchema:
        await self._session.execute(
            text(
                """
                INSERT INTO link (url, tags, filters) VALUES (:url, :tags, :filters)
                ON CONFLICT (url) DO UPDATE SET
                    tags = EXCLUDED.tags,
                    filters = EXCLUDED.filters
                """,
            ),
            {"url": link_data.url, "tags": link_data.tags, "filters": link_data.filters},
        )
        link_id_row = await self._session.execute(
            text("SELECT id FROM link WHERE url = :url"),
            {"url": link_data.url},
        )
        link_id = link_id_row.scalar_one()
        await self._session.execute(
            text(
                "INSERT INTO chat_link (chat_id, link_id) VALUES (:chat_id, :link_id) ON CONFLICT DO NOTHING",  # noqa: E501
            ),
            {"chat_id": chat_id, "link_id": link_id},
        )

        await self._session.commit()
        return link_data

    async def remove(self, chat_id: int, url: str) -> tuple[bool, LinkSchema | None]:
        link_id_row = await self._session.execute(
            text("SELECT id FROM link WHERE url = :url"),
            {"url": url},
        )
        link_id = link_id_row.scalar_one_or_none()
        if link_id is None:
            return False, None
        result: CursorResult[Any] = await self._session.execute(  # type: ignore[assignment]
            text("DELETE FROM chat_link WHERE chat_id = :chat_id AND link_id = :link_id"),
            {"chat_id": chat_id, "link_id": link_id},
        )
        if result.rowcount and result.rowcount > 0:
            return True, LinkSchema(url=url)
        await self._session.commit()
        return False, None

    async def get_all_links(self) -> Iterable[LinkSchema]:
        rows = await self._session.execute(
            text("SELECT url, tags, filters, last_scanned_at FROM link"),
        )
        return [
            LinkSchema(url=row[0], tags=row[1], filters=row[2], last_updated=row[3]) for row in rows
        ]


class SqlChatRepository(ChatRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def all_users(self) -> Iterable[int]:
        rows = await self._session.execute(text("SELECT id FROM chat"))
        return [row[0] for row in rows]

    async def has_chat(self, chat_id: int) -> bool:
        row = await self._session.execute(
            text("SELECT 1 FROM chat WHERE id = :id"),
            {"id": chat_id},
        )
        return row.scalar_one_or_none() is not None

    async def register_chat(self, chat_id: int) -> None:
        await self._session.execute(
            text("INSERT INTO chat (id) VALUES (:id) ON CONFLICT DO NOTHING"),
            {"id": chat_id},
        )
        await self._session.commit()

    async def delete_chat(self, chat_id: int) -> None:
        await self._session.execute(text("DELETE FROM chat WHERE id = :id"), {"id": chat_id})
        await self._session.commit()


class SqlChatLinkRepository(ChatLinkRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, chat_id: int) -> Iterable[LinkSchema]:
        rows = await self._session.execute(
            text(
                """
                SELECT l.url, l.tags, l.filters, l.last_scanned_at
                FROM link l JOIN chat_link cl ON l.id = cl.link_id WHERE cl.chat_id = :chat_id
                """,
            ),
            {"chat_id": chat_id},
        )
        return [
            LinkSchema(url=row[0], tags=row[1], filters=row[2], last_updated=row[3]) for row in rows
        ]
