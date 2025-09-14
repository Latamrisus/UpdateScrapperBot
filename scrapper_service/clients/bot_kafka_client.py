import asyncio
import json
import logging

from confluent_kafka import Producer

from common.clients.interfaces import BotClientProtocol
from common.schemas.schemas import LinkUpdate

logger = logging.getLogger(__name__)


class BotKafkaClient(BotClientProtocol):
    def __init__(self, producer: Producer, topic: str) -> None:
        self._producer = producer
        self._topic = topic
        self._loop = asyncio.get_event_loop()

    async def send_update(self, update: LinkUpdate) -> None:
        payload = update.model_dump(exclude_none=True)
        logger.info(payload)
        self._producer.produce(
            self._topic,
            key=str(payload.get("chat_id")),
            value=json.dumps(payload),
        )
        await self._loop.run_in_executor(None, self._producer.flush)

    async def aclose(self) -> None:
        await self._loop.run_in_executor(None, self._producer.flush)
