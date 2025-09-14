import asyncio
import json
import logging
from typing import cast

from confluent_kafka import Consumer, Producer
from telethon import TelegramClient

from common.schemas.schemas import LinkUpdate
from common.settings.kafka import kafka_settings

logger = logging.getLogger(__name__)

_consumer_conf = {
    "bootstrap.servers": kafka_settings.kafka_bootstrap_servers,
    "group.id": "bot-service",
    "auto.offset.reset": "earliest",
}

_producer_conf = {"bootstrap.servers": kafka_settings.kafka_bootstrap_servers}


async def run_kafka_updater(client: TelegramClient) -> None:
    consumer = Consumer(_consumer_conf)
    producer = Producer(_producer_conf)
    consumer.subscribe([kafka_settings.kafka_bot_topic])
    loop = asyncio.get_event_loop()
    logger.info("Kafka updater started, listening for topic %s", kafka_settings.kafka_bot_topic)
    while True:
        try:
            msg = await loop.run_in_executor(None, consumer.poll, 1.0)
            if msg is None:
                await asyncio.sleep(1)
                continue
            if err := msg.error():
                logger.error("Kafka error: %s", err)
                continue

            payload = json.loads(cast(str, msg.value()))
            update = LinkUpdate.model_validate(payload)
            logger.info(
                "Kafka updater got update for link %s, chats: %s",
                update.url,
                update.tg_chat_ids,
            )
            text = f"📢 Обновление: {update.description or ''}\n"

            for chat_id in update.tg_chat_ids:
                await client.send_message(chat_id, text)

        except (json.JSONDecodeError, TypeError):
            logger.exception("Failed to process message, sending to DLQ")
            producer.produce(kafka_settings.kafka_dlq_topic, value=msg.value())
            await loop.run_in_executor(None, producer.flush)
        except Exception:
            logger.exception("Error in kafka updater")
            await asyncio.sleep(5)
