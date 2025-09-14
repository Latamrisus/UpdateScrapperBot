import logging
from typing import Any

import httpx
from pydantic import ValidationError, parse_obj_as

from common.clients.interfaces import ScrapperClientProtocol
from common.exceptions import ScrapperApiError, ScrapperClientError, ScrapperHTTPError
from common.schemas.schemas import (
    AddLinkRequest,
    ApiErrorResponse,
    LinkResponse,
    ListLinksResponse,
    RemoveLinkRequest,
)

logger = logging.getLogger(__name__)

prefix = "api/v1"


class ScrapperHttpClient(ScrapperClientProtocol):

    def __init__(
        self,
        base_url: str = f"http://scrapper:8001/{prefix}",
        timeout: float = 10.0,
    ) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)

    async def register_chat(self, chat_id: int) -> None:
        await self._request("POST", f"/tg-chat/{chat_id}", chat_id=chat_id)

    async def unregister_chat(self, chat_id: int) -> None:
        await self._request("DELETE", f"/tg-chat/{chat_id}", chat_id=chat_id)

    async def list_links(self, chat_id: int) -> list[LinkResponse]:
        data = await self._request("GET", "/links", chat_id=chat_id)
        try:
            parsed: ListLinksResponse = ListLinksResponse.parse_obj(data)
        except ValidationError as exc:
            raise ScrapperClientError("Invalid ListLinksResponse schema") from exc
        return parsed.links

    async def add_link(
        self,
        chat_id: int,
        link: str,
        tags: list[str] | None = None,
        filters: list[str] | None = None,
    ) -> LinkResponse:
        body = AddLinkRequest(link=link, tags=tags or [], filters=filters or [])
        data = await self._request("POST", "/links", chat_id=chat_id, json=body.model_dump())
        return parse_obj_as(LinkResponse, data)

    async def remove_link(self, chat_id: int, link: str) -> LinkResponse:
        body = RemoveLinkRequest(link=link)
        data = await self._request("DELETE", "/links", chat_id=chat_id, json=body.model_dump())
        return parse_obj_as(LinkResponse, data)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _request(
        self,
        method: str,
        url: str,
        *,
        chat_id: int | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> Any:  # noqa: ANN401
        headers = kwargs.pop("headers", {})
        if chat_id is not None:
            headers["Tg-Chat-Id"] = str(chat_id)
        try:
            response = await self._client.request(method, url, headers=headers, **kwargs)
            if response.is_success:
                return response.json() if response.content else None
            if response.headers.get("content-type", "").startswith("application/json"):
                error = ApiErrorResponse.parse_obj(response.json())
                raise ScrapperApiError(error)
            raise ScrapperHTTPError(response.status_code, response.text)
        except httpx.HTTPError as exc:
            logger.exception(
                "scrapper_request_failed",
                extra={"extra": {"method": method, "url": url, "error": str(exc)}},
            )
            raise ScrapperClientError("Network error") from exc
