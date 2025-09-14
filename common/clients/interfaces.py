from typing import Protocol

from common.schemas.schemas import LinkResponse, LinkUpdate


class BotClientProtocol(Protocol):
    async def send_update(self, update: LinkUpdate) -> None: ...

    async def aclose(self) -> None: ...


class ScrapperClientProtocol(Protocol):
    async def register_chat(self, chat_id: int) -> None: ...

    async def unregister_chat(self, chat_id: int) -> None: ...

    async def list_links(self, chat_id: int) -> list[LinkResponse]: ...

    async def add_link(
        self,
        chat_id: int,
        link: str,
        tags: list[str] | None = None,
        filters: list[str] | None = None,
    ) -> LinkResponse: ...

    async def remove_link(self, chat_id: int, link: str) -> LinkResponse: ...

    async def aclose(self) -> None: ...
