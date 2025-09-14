import asyncio
import json
import uuid
from typing import Any, cast

from confluent_kafka import Consumer, KafkaError, Producer

from common.clients.interfaces import ScrapperClientProtocol
from common.schemas.schemas import LinkResponse


class ScrapperKafkaClient(ScrapperClientProtocol):
    def __init__(
        self,
        producer: Producer,
        consumer: Consumer,
        req_topic: str,
        reply_topic: str,
        timeout: float = 10.0,
    ) -> None:
        self._prod = producer
        self._cons = consumer
        self._req_topic = req_topic
        self._reply_topic = reply_topic
        self._timeout = timeout
        self._cons.subscribe([reply_topic])
        self._loop = asyncio.get_event_loop()

    async def _rpc(self, message: dict[str, Any]) -> Any:  # noqa: ANN401
        corr_id = str(uuid.uuid4())
        message["correlation_id"] = corr_id
        self._prod.produce(
            self._req_topic,
            value=json.dumps(message),
            headers=[("correlation_id", corr_id)],
        )
        await self._loop.run_in_executor(None, self._prod.flush)

        deadline = self._loop.time() + self._timeout
        while self._loop.time() < deadline:
            msg = await self._loop.run_in_executor(None, self._cons.poll, 1.0)
            if msg is None:
                continue
            if msg.error():
                err = msg.error()
                if err.code() != KafkaError._PARTITION_EOF:  # noqa: SLF001
                    raise RuntimeError(f"Kafka error: {err}")
                continue
            data = json.loads(msg.value())
            if data.get("correlation_id") == corr_id:
                return data

        raise TimeoutError(f"No reply in {self._timeout}s")

    async def register_chat(self, chat_id: int) -> None:
        await self._rpc({"action": "register_chat", "chat_id": chat_id})

    async def unregister_chat(self, chat_id: int) -> None:
        await self._rpc({"action": "unregister_chat", "chat_id": chat_id})

    async def list_links(self, chat_id: int) -> list[LinkResponse]:
        data = await self._rpc({"action": "list_links", "chat_id": chat_id})
        if data and "links" in data and isinstance(data["links"], list):
            return [LinkResponse.model_validate(link) for link in data["links"]]
        return []

    async def add_link(
        self,
        chat_id: int,
        link: str,
        tags: list[str] | None = None,
        filters: list[str] | None = None,
    ) -> Any:  # noqa: ANN401
        return await cast(  # type: ignore[misc]
            LinkResponse,
            self._rpc(
                {
                    "action": "add_link",
                    "chat_id": chat_id,
                    "link": link,
                    "tags": tags,
                    "filters": filters,
                },
            ),
        )

    async def remove_link(self, chat_id: int, link: str) -> LinkResponse:
        return await cast(  # type: ignore[no-any-return, misc]
            LinkResponse,
            self._rpc({"action": "remove_link", "chat_id": chat_id, "link": link}),
        )

    async def aclose(self) -> None:
        self._cons.close()
