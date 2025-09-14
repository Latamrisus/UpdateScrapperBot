import logging

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy.ext.asyncio import AsyncSession

from common.schemas.schemas import ApiErrorResponse
from scrapper_service.dependencies import get_chat_repository
from scrapper_service.models.database import get_async_session

logger = logging.getLogger(__name__)

tg_chat_router = APIRouter(tags=["TG Chat"])


@tg_chat_router.post(
    "/tg-chat/{id}",
    responses={400: {"model": ApiErrorResponse}},
)
async def register_chat(
    id: int = Path(),  # noqa: A002
    session: AsyncSession = Depends(get_async_session),
) -> None:
    chats_repo = get_chat_repository(session)
    if await chats_repo.has_chat(id):
        logger.info("Chat %s already registered – idempotent OK", id)
    else:
        await chats_repo.register_chat(id)
        logger.info("Chat %s registered", id)


@tg_chat_router.delete(
    "/tg-chat/{id}",
    responses={
        400: {"model": ApiErrorResponse},
        404: {"model": ApiErrorResponse},
    },
)
async def delete_chat(
    id: int = Path(),  # noqa: A002
    session: AsyncSession = Depends(get_async_session),
) -> None:
    chats_repo = get_chat_repository(session)
    if not await chats_repo.has_chat(id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=ApiErrorResponse(
                description="Чат не существует",
                code="404",
            ).model_dump(),
        )
    await chats_repo.delete_chat(id)
    logger.info("Chat %s deleted", id)
