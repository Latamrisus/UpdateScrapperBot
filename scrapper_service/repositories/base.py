import abc
from typing import Iterable

from common.models.link_schema import LinkSchema


class LinkRepository(abc.ABC):
    @abc.abstractmethod
    async def add(self, chat_id: int, url: LinkSchema) -> LinkSchema: ...

    @abc.abstractmethod
    async def remove(self, chat_id: int, url: str) -> tuple[bool, LinkSchema | None]: ...

    @abc.abstractmethod
    async def get_all_links(self) -> Iterable[LinkSchema]: ...


class ChatRepository(abc.ABC):
    @abc.abstractmethod
    async def all_users(self) -> Iterable[int]: ...

    @abc.abstractmethod
    async def has_chat(self, chat_id: int) -> bool: ...

    @abc.abstractmethod
    async def register_chat(self, chat_id: int) -> None: ...

    @abc.abstractmethod
    async def delete_chat(self, chat_id: int) -> None: ...


class ChatLinkRepository(abc.ABC):
    @abc.abstractmethod
    async def list(self, chat_id: int) -> Iterable[LinkSchema]: ...
