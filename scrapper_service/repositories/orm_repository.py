from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from common.models.link_schema import LinkSchema
from scrapper_service.models.models import Chat, Link
from scrapper_service.repositories.base import (
    ChatLinkRepository,
    ChatRepository,
    LinkRepository,
)


class OrmLinkRepository(LinkRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, chat_id: int, link_data: LinkSchema) -> LinkSchema:
        existing_link = await self._session.scalar(select(Link).where(Link.url == link_data.url))
        if not existing_link:
            link = Link(
                url=link_data.url,
                tags=link_data.tags,
                filters=link_data.filters,
            )
            self._session.add(link)
        else:
            link = existing_link
            link.tags = link_data.tags
            link.filters = link_data.filters  # type: ignore[assignment]

        result = await self._session.execute(
            select(Chat).options(selectinload(Chat.links)).where(Chat.id == chat_id),
        )
        chat = result.scalar_one_or_none()

        if chat and link not in chat.links:
            chat.links.append(link)

        await self._session.commit()
        await self._session.refresh(link)

        return LinkSchema(
            url=link.url,
            tags=link.tags,
            filters=link.filters,
            last_updated=link.last_scanned_at,
        )

    async def remove(self, chat_id: int, url: str) -> tuple[bool, LinkSchema | None]:
        result = await self._session.execute(
            select(Chat).options(selectinload(Chat.links)).where(Chat.id == chat_id),
        )
        chat = result.scalar_one_or_none()

        if not chat:
            return False, None

        link_to_remove = next((link for link in chat.links if link.url == url), None)

        if link_to_remove:
            chat.links.remove(link_to_remove)
            await self._session.commit()
            return True, LinkSchema(
                url=link_to_remove.url,
                tags=link_to_remove.tags,
                filters=link_to_remove.filters,
                last_updated=link_to_remove.last_scanned_at,
            )

        return False, None

    async def get_all_links(self) -> Iterable[LinkSchema]:
        result = await self._session.scalars(select(Link))
        all_links = result.all()
        return [
            LinkSchema(
                url=link.url,
                tags=link.tags,
                filters=link.filters,
                last_updated=link.last_scanned_at,
            )
            for link in all_links
        ]


class OrmChatRepository(ChatRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def all_users(self) -> Iterable[int]:
        res = await self._session.scalars(select(Chat.id))
        return res.all()

    async def has_chat(self, chat_id: int) -> bool:
        result = await self._session.execute(select(Chat.id).where(Chat.id == chat_id))
        return result.scalar_one_or_none() is not None

    async def register_chat(self, chat_id: int) -> None:
        chat = Chat(id=chat_id)
        self._session.add(chat)
        await self._session.commit()

    async def delete_chat(self, chat_id: int) -> None:
        result = await self._session.execute(select(Chat).where(Chat.id == chat_id))
        chat = result.scalar_one_or_none()
        if chat:
            await self._session.delete(chat)
            await self._session.commit()


class OrmChatLinkRepository(ChatLinkRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, chat_id: int) -> Iterable[LinkSchema]:
        result = await self._session.execute(
            select(Chat).options(selectinload(Chat.links)).where(Chat.id == chat_id),
        )
        chat = result.scalar_one_or_none()
        if not chat:
            return []
        return [
            LinkSchema(
                url=link.url,
                tags=link.tags,
                filters=link.filters,
                last_updated=link.last_scanned_at,
            )
            for link in chat.links
        ]
