from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from common.settings.app import app_settings
from scrapper_service.models.database import get_async_session
from scrapper_service.repositories.base import (
    ChatLinkRepository,
    ChatRepository,
    LinkRepository,
)
from scrapper_service.repositories.orm_repository import (
    OrmChatLinkRepository,
    OrmChatRepository,
    OrmLinkRepository,
)
from scrapper_service.repositories.sql_repository import (
    SqlChatLinkRepository,
    SqlChatRepository,
    SqlLinkRepository,
)


def get_link_repository(session: AsyncSession = Depends(get_async_session)) -> LinkRepository:
    if app_settings.database_access_type == "ORM":
        return OrmLinkRepository(session)
    return SqlLinkRepository(session)


def get_chat_repository(session: AsyncSession = Depends(get_async_session)) -> ChatRepository:
    if app_settings.database_access_type == "ORM":
        return OrmChatRepository(session)
    return SqlChatRepository(session)


def get_chat_link_repository(
    session: AsyncSession = Depends(get_async_session),
) -> ChatLinkRepository:
    if app_settings.database_access_type == "ORM":
        return OrmChatLinkRepository(session)
    return SqlChatLinkRepository(session)
