import asyncio
import datetime as dt
import logging
from contextlib import suppress
from typing import TYPE_CHECKING, Any

from common.clients.interfaces import BotClientProtocol
from common.models.link_schema import LinkSchema
from common.schemas.schemas import LinkUpdate
from scrapper_service.clients.gh_client import GitHubClient
from scrapper_service.clients.so_client import StackOverflowClient
from scrapper_service.dependencies import get_chat_link_repository, get_chat_repository
from scrapper_service.models.database import get_session_context
from scrapper_service.models.models import Link

if TYPE_CHECKING:
    from collections.abc import Coroutine

logger = logging.getLogger(__name__)


class Scheduler:
    def __init__(
        self,
        bot_client: BotClientProtocol,
        interval_sec: int = 30,
    ) -> None:
        self._bot = bot_client
        self._interval = interval_sec
        self._gh = GitHubClient()
        self._so = StackOverflowClient()
        self._check_after = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
        self._task: asyncio.Task | None = None  # type:ignore[type-arg]

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run_forever())

    async def shutdown(self) -> None:
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
        await asyncio.gather(self._gh.aclose(), self._so.aclose(), self._bot.aclose())

    async def run_forever(self) -> None:
        while True:
            await self._tick()
            await asyncio.sleep(self._interval)

    async def aclose(self) -> None:
        await asyncio.gather(self._gh.aclose(), self._so.aclose())

    async def _tick(self) -> None:
        tasks: list[Coroutine[Any, Any, None]] = []
        async with get_session_context() as session:
            chat_repo = get_chat_repository(session)
            chat_link_repo = get_chat_link_repository(session)
            all_chat_ids = await chat_repo.all_users()
            for chat_id in all_chat_ids:
                links = await chat_link_repo.list(chat_id)
                for link in links:
                    tasks.append(self._check_link(chat_id, link))  # noqa:  PERF401

        logger.debug("tick", extra={"tasks": len(tasks)})
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._check_after = dt.datetime.now(dt.UTC)

    async def _check_link(self, chat_id: int, link: LinkSchema) -> None:
        since = link.last_updated or self._check_after
        updates: list[Any] = []
        if "github.com" in link.domain():
            updates = await self._gh.get_updates(
                "/".join(link.url.split("/")[-2:]),
                since=since,
            )
        elif "stackoverflow.com" in link.domain():
            try:
                parts = link.url.rstrip("/").split("/")
                q_id = int(parts[parts.index("questions") + 1])
                updates = await self._so.get_updates(q_id, since=since)
            except (ValueError, IndexError):
                updates = []

        if not updates:
            return

        for update in updates:
            if "github.com" in link.domain():
                description = (
                    f'New {update.type} in GitHub repository: "{update.title}"\n'
                    f"URL: {update.url}\n"
                    f"User: {update.user}\n"
                    f'At: {update.created_at.strftime("%Y-%m-%d %H:%M:%S")} UTC\n'
                    f"Preview:\n{update.body[:200]}"
                )
            else:
                description = (
                    f'New {update.type} in StackOverflow question: "{update.question_title}"\n'
                    f"User: {update.user}\n"
                    f'At: {update.created_at.strftime("%Y-%m-%d %H:%M:%S")} UTC\n'
                    f"Preview:\n{update.body[:200]}"
                )

            logger.info(
                "notify_from_scheduler",
                extra={"extra": {"chat_id": chat_id, "url": link.url}},
            )
            await self._bot.send_update(
                LinkUpdate(
                    id=chat_id,
                    url=update.url,
                    description=description,
                    tg_chat_ids=[chat_id],
                ),
            )
        new_last_updated = max(upd.created_at for upd in updates)
        async with get_session_context() as session:
            await session.execute(
                update(Link).where(Link.url == link.url).values(last_scanned_at=new_last_updated),
            )
            await session.commit()
