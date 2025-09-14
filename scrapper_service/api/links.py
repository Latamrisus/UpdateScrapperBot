import logging

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from common.models.link_schema import LinkSchema
from common.schemas.schemas import (
    AddLinkRequest,
    ApiErrorResponse,
    LinkResponse,
    ListLinksResponse,
    RemoveLinkRequest,
)
from scrapper_service.dependencies import (
    get_chat_link_repository,
    get_chat_repository,
    get_link_repository,
)
from scrapper_service.models.database import get_async_session

router = APIRouter(tags=["Links"])
logger = logging.getLogger(__name__)


def _to_response(
    chat_id: int,
    link: LinkSchema,
) -> LinkResponse:
    return LinkResponse(
        id=chat_id,
        url=link.url,
        tags=link.tags,
        filters=link.filters,
    )


@router.get(
    "/links",
    response_model=ListLinksResponse,
    responses={400: {"model": ApiErrorResponse}},
)
async def list_links(
    tg_chat_id: int = Header(alias="Tg-Chat-Id"),
    session: AsyncSession = Depends(get_async_session),
) -> ListLinksResponse:
    chat_links_repo = get_chat_link_repository(session)
    links = list(await chat_links_repo.list(tg_chat_id))
    logger.info("api_list_links", extra={"extra": {"chat_id": tg_chat_id}})
    return ListLinksResponse(
        links=[_to_response(tg_chat_id, link_item) for link_item in links],
        size=len(links),
    )


@router.post(
    "/links",
    response_model=LinkResponse,
    responses={400: {"model": ApiErrorResponse}},
)
async def add_link(
    payload: AddLinkRequest,
    tg_chat_id: int = Header(alias="Tg-Chat-Id"),
    session: AsyncSession = Depends(get_async_session),
) -> LinkResponse:
    chats_repo = get_chat_repository(session)
    if not await chats_repo.has_chat(tg_chat_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=ApiErrorResponse(
                description="Чат не зарегистрирован. Зарегистрируйте чат перед добавлением ссылок.",
                code="404",
            ).model_dump(),
        )
    links_repo = get_link_repository(session)
    link_schema = LinkSchema(url=str(payload.link), tags=payload.tags, filters=payload.filters)
    link = await links_repo.add(tg_chat_id, link_schema)
    logger.info("api_add_link", extra={"extra": {"chat_id": tg_chat_id, "url": link.url}})
    return _to_response(tg_chat_id, link)


@router.delete(
    "/links",
    response_model=LinkResponse,
    responses={
        400: {"model": ApiErrorResponse},
        404: {"model": ApiErrorResponse},
    },
)
async def remove_link(
    payload: RemoveLinkRequest,
    tg_chat_id: int = Header(alias="Tg-Chat-Id"),
    session: AsyncSession = Depends(get_async_session),
) -> LinkResponse:
    links_repo = get_link_repository(session)
    removed, link = await links_repo.remove(tg_chat_id, str(payload.link))
    if not removed or link is None:
        logger.info(
            "api_remove_link_not_found",
            extra={"extra": {"chat_id": tg_chat_id, "url": str(payload.link)}},
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=ApiErrorResponse(
                description="Ссылка не найдена",
                code="404",
            ).model_dump(),
        )
    logger.info(
        "api_remove_link",
        extra={"extra": {"chat_id": tg_chat_id, "url": link.url}},
    )
    return _to_response(tg_chat_id, link)
