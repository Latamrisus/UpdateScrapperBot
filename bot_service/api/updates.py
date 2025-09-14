import logging

from fastapi import APIRouter, Depends, status
from telethon import TelegramClient

from bot_service.bot_init import get_tg_client
from common.schemas.schemas import ApiErrorResponse, LinkUpdate

router = APIRouter(tags=["Bot"])
logger = logging.getLogger(__name__)


@router.post(
    "/updates",
    status_code=status.HTTP_200_OK,
    responses={400: {"model": ApiErrorResponse}},
)
async def push_update(update: LinkUpdate, client: TelegramClient = Depends(get_tg_client)) -> None:
    for chat_id in update.tg_chat_ids:
        await client.send_message(
            chat_id,
            f"📢 Обновление: {update.description or ''}\n",
        )
