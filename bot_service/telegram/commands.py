import json
import logging
from urllib.parse import urlparse

from telethon import TelegramClient, events

from bot_service.fsm import DATA_KEY, STATE_KEY, FSMStorage, State
from bot_service.redis_client import redis_client
from common.clients.interfaces import ScrapperClientProtocol
from common.exceptions import ScrapperApiError
from common.log_setup import setup_logger
from common.schemas.schemas import LinkResponse
from common.settings.app import app_settings

logger = setup_logger(name="my_app", level=logging.INFO)

KNOWN_COMMANDS: set[str] = {
    "/start",
    "/help",
    "/track",
    "/untrack",
    "/list",
    "/chat_id",
    "/cancel",
}
CANCEL_WORDS: set[str] = {"отмена", "cancel", "/cancel"}

LEN_STR: int = 2


def _link_is_valid(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


async def _link_exists(scrapper: ScrapperClientProtocol, chat_id: int, link: str) -> bool:
    try:
        links: list[LinkResponse] = await scrapper.list_links(chat_id)
    except Exception:  # noqa: BLE001
        return False
    if isinstance(links, dict):
        return any(lll["url"] == link for lll in links["links"])
    else:
        return any(lll.url == link for lll in links)


def register_handlers(  # noqa: PLR0915, C901
    client: TelegramClient,
    fsm: FSMStorage,
    scrapper: ScrapperClientProtocol,
) -> None:
    @client.on(events.NewMessage(pattern=r"^/start$"))  # type: ignore[misc]
    async def _start(event: events.NewMessage.Event) -> None:
        try:
            await scrapper.register_chat(event.chat_id)
            logger.info(
                "chat_registered",
                extra={"extra": {"chat_id": event.chat_id}},
            )
        except ScrapperApiError as api_exc:
            logger.info(
                "chat_already_registered",
                extra={
                    "extra": {
                        "chat_id": event.chat_id,
                        "err": api_exc.error.code,
                    },
                },
            )
        except Exception as exc:
            logger.exception(
                str(exc),  # noqa: TRY401
                extra={"extra": {"chat_id": event.chat_id, "error": str(exc)}},
            )
            await event.respond("Не удалось зарегистрировать чат 😔")
            return

        await event.respond("Привет! Я бот-агрегатор. Команды: /help")

    @client.on(events.NewMessage(pattern=r"^/help$"))  # type: ignore[misc]
    async def _help(event: events.NewMessage.Event) -> None:
        await event.respond(
            "/track [ссылка] – начать отслеживать\n"
            "/untrack <ссылка> – перестать отслеживать\n"
            "/list – ваши ссылки\n"
            "/chat_id – узнать id чата\n"
            "/cancel – отменить текущую команду",
        )

    @client.on(events.NewMessage(pattern=r"^/list$"))  # type: ignore[misc]
    async def _list_cmd(event: events.NewMessage.Event) -> None:
        chat_id = event.chat_id
        cache_key = f"list_cache:{chat_id}"
        try:
            if app_settings.use_redis:
                cached_links_json = await redis_client.get(cache_key)
                if cached_links_json:
                    logger.info("Cache hit for chat %d", chat_id)
                    links_data = json.loads(cached_links_json)
                    links = [LinkResponse.model_validate(link) for link in links_data]
                else:
                    logger.info("Cache miss for chat %d", chat_id)
                    links = await scrapper.list_links(chat_id)
                    links_data = [link.model_dump() for link in links]
                    await redis_client.set(
                        cache_key,
                        json.dumps(links_data),
                        ex=app_settings.list_cache_ttl_seconds,
                    )
            else:
                links = await scrapper.list_links(chat_id)
        except Exception as exc:
            logger.exception(
                str(exc),  # noqa: TRY401
                extra={"extra": {"chat_id": chat_id, "error": str(exc)}},
            )
            await event.respond("Не удалось получить список ссылок 😔")
            return

        if not links:
            await event.respond("Список пуст")
        else:
            lines = "\n".join(f"• {link.url}" for link in links)
            await event.respond(f"Ваши ссылки:\n{lines}")

        logger.info("cmd_list", extra={"extra": {"chat_id": chat_id}})

    @client.on(events.NewMessage(pattern=r"^/untrack(?:\s+(?P<link>\S+))?$"))  # type: ignore[misc]
    async def _untrack_cmd(event: events.NewMessage.Event) -> None:
        link = (event.pattern_match.group("link") or "").strip()
        chat_id = event.chat_id
        cache_key = f"list_cache:{chat_id}"
        if not link:
            await event.respond("Укажите ссылку после /untrack")
            return
        if not _link_is_valid(link):
            await event.respond("Не похоже на ссылку, попробуйте снова")
            return
        if not await _link_exists(scrapper, event.chat_id, link):
            await event.respond("Эта ссылка не отслеживается")
            return
        try:
            await scrapper.remove_link(event.chat_id, link)
            if app_settings.use_redis:
                await redis_client.delete(cache_key)
            await event.respond("Убрано ✅")
            logger.info(
                "cmd_untrack",
                extra={"extra": {"chat_id": event.chat_id, "url": link}},
            )
        except ScrapperApiError as api_exc:
            await event.respond("Эта ссылка не отслеживается")
            logger.info(
                "cmd_untrack_not_found",
                extra={"extra": {"chat_id": event.chat_id, "url": link, "err": api_exc}},
            )
        except Exception as exc:
            logger.exception(
                "untrack_failed",
                extra={"extra": {"chat_id": event.chat_id, "url": link, "error": str(exc)}},
            )
            await event.respond("Ошибка удаления ссылки")

    @client.on(events.NewMessage(pattern=r"^/track(?:\s+(?P<link>\S+))?$"))  # type: ignore[misc]
    async def _track_cmd(event: events.NewMessage.Event) -> None:
        link = (event.pattern_match.group("link") or "").strip()

        if link:
            if not _link_is_valid(link):
                await event.respond("Не похоже на ссылку, попробуйте снова")
                raise events.StopPropagation

            if await _link_exists(scrapper, event.chat_id, link):
                await event.respond("Ссылка уже отслеживается")
                raise events.StopPropagation

            fsm[event.chat_id][DATA_KEY] = {"url": link}
            fsm[event.chat_id][STATE_KEY] = State.WAIT_TAGS
            await event.respond("Введите теги через пробел (или «-»)")
            logger.info(
                "cmd_track_start",
                extra={"extra": {"chat_id": event.chat_id, "url": link}},
            )
        else:
            fsm[event.chat_id][STATE_KEY] = State.WAIT_LINK
            await event.respond("Отправьте ссылку для отслеживания")
            logger.info(
                "cmd_track_wait_link",
                extra={"extra": {"chat_id": event.chat_id}},
            )
        raise events.StopPropagation

    @client.on(events.NewMessage)  # type: ignore[misc]
    async def _generic(event: events.NewMessage.Event) -> None:  # noqa: C901, PLR0912, PLR0915
        state = fsm[event.chat_id][STATE_KEY]
        text = event.raw_text.strip()
        if state != State.IDLE and text.lower() in CANCEL_WORDS:
            fsm[event.chat_id][STATE_KEY] = State.IDLE
            fsm[event.chat_id][DATA_KEY].clear()
            await event.respond("Команда отменена")
            logger.info(
                "cmd_cancel",
                extra={"extra": {"chat_id": event.chat_id, "state": state}},
            )
            return

        if state == State.IDLE:
            if text.startswith("/") and text.split()[0] not in KNOWN_COMMANDS:
                await event.respond(
                    "Неизвестная команда. Используйте /help, чтобы увидеть список доступных.",
                )
                logger.info(
                    "cmd_unknown",
                    extra={"extra": {"chat_id": event.chat_id, "cmd": text}},
                )
            return

        if state == State.WAIT_LINK:
            if not _link_is_valid(text):
                await event.respond("Не похоже на ссылку, попробуйте снова")
                return
            if await _link_exists(scrapper, event.chat_id, text):
                await event.respond("Ссылка уже отслеживается")
                fsm[event.chat_id][STATE_KEY] = State.IDLE
                return

            fsm[event.chat_id][DATA_KEY]["url"] = text
            fsm[event.chat_id][STATE_KEY] = State.WAIT_TAGS
            await event.respond("Введите теги через пробел (или «-»)")
            return

        if state == State.WAIT_TAGS:
            tags = [tag for tag in text.split() if tag != "-"]
            fsm[event.chat_id][DATA_KEY]["tags"] = tags
            fsm[event.chat_id][STATE_KEY] = State.WAIT_FILTERS
            await event.respond("Настройте фильтры (user:<name> type:<comment>) или «-»")
            return

        if state == State.WAIT_FILTERS:
            filters = [flt for flt in text.split() if flt != "-"]
            data = fsm[event.chat_id][DATA_KEY]
            chat_id = event.chat_id
            cache_key = f"list_cache:{chat_id}"

            try:
                await scrapper.add_link(
                    chat_id=chat_id,
                    link=data["url"],
                    tags=data.get("tags", []),
                    filters=filters,
                )
                if app_settings.use_redis:
                    await redis_client.delete(cache_key)
                await event.respond("Добавлено ✅")
                logger.info(
                    "cmd_track_done",
                    extra={"extra": {"chat_id": event.chat_id, "url": data["url"]}},
                )
            except ScrapperApiError as api_exc:
                await event.respond("Ссылка уже отслеживается")
                logger.info(
                    "cmd_track_exists",
                    extra={
                        "extra": {"chat_id": event.chat_id, "url": data["url"], "err": api_exc},
                    },
                )
            except Exception as exc:
                await event.respond("Не удалось добавить ссылку")
                logger.exception(
                    "track_failed",
                    extra={
                        "extra": {"chat_id": event.chat_id, "url": data["url"], "error": str(exc)},
                    },
                )
            finally:
                fsm[event.chat_id][STATE_KEY] = State.IDLE
                fsm[event.chat_id][DATA_KEY].clear()
