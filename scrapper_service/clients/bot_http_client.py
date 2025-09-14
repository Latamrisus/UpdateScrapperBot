import logging

import httpx

from common.clients.interfaces import BotClientProtocol
from common.schemas.schemas import LinkUpdate

logger = logging.getLogger(__name__)


class BotHttpClient(BotClientProtocol):
    def __init__(self, base_url: str = "http://bot:8000/api/v1", timeout: float = 10.0) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def send_update(self, update: LinkUpdate) -> None:
        try:
            response = await self._client.post(
                "/updates",
                json=update.model_dump(exclude_none=True),
            )
            response.raise_for_status()
            logger.debug("update_sent", extra={"extra": update.model_dump()})
        except httpx.HTTPStatusError as exc:
            logger.exception(
                "bot_service_http_error",
                extra={"extra": {"status": exc.response.status_code, "body": exc.response.text}},
            )
        except httpx.HTTPError as exc:
            logger.exception("bot_service_generic_error", extra={"extra": {"error": str(exc)}})
