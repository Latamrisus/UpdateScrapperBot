import asyncio
import json
import time
import uuid
from typing import Callable
from unittest.mock import AsyncMock, patch

import pytest
from confluent_kafka import Consumer, KafkaError, Producer
from testcontainers.kafka import KafkaContainer

from bot_service.kafka_updates import run_kafka_updater
from common.schemas.schemas import LinkUpdate


BOT_TOPIC = "bot-updates"
DLQ_TOPIC = "dlq"

@pytest.fixture(scope="module")
def kafka_container():
    with KafkaContainer("confluentinc/cp-kafka:7.6.1") as kafka:
        yield kafka


@pytest.fixture(scope="module")
def kafka_producer(kafka_container: KafkaContainer):
    prod = Producer({"bootstrap.servers": kafka_container.get_bootstrap_server()})
    yield prod
    prod.flush(5)


@pytest.fixture
def bot_consumer(kafka_container: KafkaContainer):
    cons = Consumer(
        {
            "bootstrap.servers": kafka_container.get_bootstrap_server(),
            "group.id": "test-bot-consumer",
            "auto.offset.reset": "earliest",
        },
    )
    yield cons
    cons.close()


@pytest.fixture
def dlq_consumer(kafka_container: KafkaContainer):
    cons = Consumer(
        {
            "bootstrap.servers": kafka_container.get_bootstrap_server(),
            "group.id": f"dlq-consumer-{uuid.uuid4()}",
            "auto.offset.reset": "earliest",
        },
    )
    cons.subscribe([DLQ_TOPIC])
    yield cons
    cons.close()

class StoppableConsumer:
    def __init__(self, inner: Consumer, sleep: float = 0.5):
        self._inner = inner
        self._done = False
        self._sleep = sleep

    def poll(self, timeout: float = 1.0):
        if not self._done:
            deadline = time.time() + timeout
            msg = None
            while msg is None:
                msg = self._inner.poll(self._sleep)
                if time.time() > deadline:
                    deadline = time.time() + timeout
            self._done = True
            return msg
        raise asyncio.CancelledError

    def __getattr__(self, item):
        return getattr(self._inner, item)

def wait_for_value(consumer: Consumer, expected: str, timeout: float = 10):
    end = time.time() + timeout
    while time.time() < end:
        msg = consumer.poll(1)
        if msg is None:
            continue
        if msg.error():
            if msg.error().code() in (
                KafkaError._PARTITION_EOF,
                KafkaError.UNKNOWN_TOPIC_OR_PART,
            ):
                continue
            raise RuntimeError(msg.error())
        val = msg.value().decode()
        if val == expected:
            return
    raise AssertionError(f"Value '{expected}' not found in DLQ within {timeout}s")

@pytest.mark.asyncio
@patch("bot_service.kafka_updates.kafka_settings")
async def test_valid_message_processed(
    mock_settings,
    kafka_producer: Producer,
    bot_consumer: Consumer,
    kafka_container: KafkaContainer,
):
    mock_settings.kafka_bootstrap_servers = kafka_container.get_bootstrap_server()
    mock_settings.kafka_bot_topic = BOT_TOPIC
    mock_settings.kafka_dlq_topic = DLQ_TOPIC

    update = LinkUpdate(
        id=1, url="http://example.com", description="Integration ✅", tg_chat_ids=[7]
    )
    kafka_producer.produce(BOT_TOPIC, value=update.model_dump_json())
    kafka_producer.flush(10)

    mock_tg = AsyncMock()

    with patch("bot_service.kafka_updates.Producer", return_value=kafka_producer), \
         patch("bot_service.kafka_updates.Consumer",
               return_value=StoppableConsumer(bot_consumer)):
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(run_kafka_updater(mock_tg), 15)

    mock_tg.send_message.assert_awaited_once_with(
        7,
        "📢 Обновление: Integration ✅\n",
    )


@pytest.mark.asyncio
@patch("bot_service.kafka_updates.kafka_settings")
async def test_invalid_json_goes_to_dlq(
    mock_settings,
    kafka_producer: Producer,
    bot_consumer: Consumer,
    dlq_consumer: Consumer,
    kafka_container: KafkaContainer,
):
    mock_settings.kafka_bootstrap_servers = kafka_container.get_bootstrap_server()
    mock_settings.kafka_bot_topic = BOT_TOPIC
    mock_settings.kafka_dlq_topic = DLQ_TOPIC

    invalid_payload = "not a valid json"
    kafka_producer.produce(BOT_TOPIC, value=invalid_payload)
    kafka_producer.flush(10)

    mock_tg = AsyncMock()

    with patch("bot_service.kafka_updates.Producer", return_value=kafka_producer), \
         patch("bot_service.kafka_updates.Consumer",
               return_value=StoppableConsumer(bot_consumer)):
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(run_kafka_updater(mock_tg), 15)

    mock_tg.send_message.assert_not_called()
    kafka_producer.flush(5)

    wait_for_value(dlq_consumer, invalid_payload, 15)

