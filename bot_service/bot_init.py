import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from telethon import TelegramClient

from bot_service.fsm import FSMStorage
from bot_service.settings import TGBotSettings
from bot_service.telegram import register_chat_id_handler
from bot_service.telegram.commands import register_handlers
from common.clients.factory import get_scrapper_client

logger = logging.getLogger(__name__)


@lru_cache
def _get_settings() -> TGBotSettings:
    return TGBotSettings()  # type: ignore[call-arg]


@lru_cache(maxsize=1)
def _make_raw_client() -> TelegramClient:
    settings = _get_settings()
    tg = TelegramClient(
        "fastapi_bot_session",
        settings.api_id,
        settings.api_hash,
    )
    fsm = FSMStorage()
    scrapper_client = get_scrapper_client()
    register_chat_id_handler(tg)
    register_handlers(tg, fsm, scrapper_client)
    return tg


@asynccontextmanager
async def _client_cm() -> AsyncIterator[TelegramClient]:
    settings = _get_settings()
    tg = _make_raw_client()
    await tg.start(bot_token=settings.token)
    try:
        yield tg
    finally:
        await tg.disconnect()


client = _client_cm()


async def get_tg_client() -> TelegramClient:
    return _make_raw_client()
