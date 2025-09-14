import logging

from telethon import TelegramClient, events

logger = logging.getLogger(__name__)


def register_chat_id_handler(client: TelegramClient) -> None:
    @client.on(events.NewMessage(pattern=r"^/chat_id$"))  # type: ignore[misc]
    async def _chat_id(event: events.NewMessage.Event) -> None:
        await event.respond(f"Ваш chat_id → **{event.chat_id}**")
        logger.info("cmd_chat_id", extra={"extra": {"chat_id": event.chat_id}})
