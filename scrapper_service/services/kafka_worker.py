import asyncio
import contextlib
import json
import logging
import traceback

from confluent_kafka import Consumer, KafkaError, Producer
from confluent_kafka.admin import AdminClient
from confluent_kafka.cimpl import NewTopic

from common.models.link_schema import LinkSchema
from common.schemas.schemas import ApiErrorResponse, LinkResponse, ListLinksResponse
from common.settings.kafka import kafka_settings
from scrapper_service.dependencies import (
    get_chat_link_repository,
    get_chat_repository,
    get_link_repository,
)
from scrapper_service.models.database import get_session_context
from scrapper_service.utils import ensure_no_datetimes

logger = logging.getLogger(__name__)

_consumer_conf = {
    "bootstrap.servers": kafka_settings.kafka_bootstrap_servers,
    "group.id": "scrapper-service",
    "auto.offset.reset": "earliest",
}
_producer_conf = {"bootstrap.servers": kafka_settings.kafka_bootstrap_servers}


def ensure_topics_exist(bootstrap: str, topics: list[str]) -> None:
    admin = AdminClient({"bootstrap.servers": bootstrap})
    new_topics = [NewTopic(t, num_partitions=1, replication_factor=1) for t in topics]
    fs = admin.create_topics(new_topics, request_timeout=10)
    for f in fs.values():
        with contextlib.suppress(Exception):
            f.result()


async def handle_request(  # noqa: PLR0912, PLR0915
    msg_value: dict,  # type:ignore[type-arg]
) -> dict:  # type:ignore[type-arg]
    action = msg_value.get("action")
    chat_id = msg_value.get("chat_id")
    corr_id = msg_value.get("correlation_id")
    response: dict = {"correlation_id": corr_id}  # type:ignore[type-arg]

    try:
        async with get_session_context() as session:
            chat_repo = get_chat_repository(session)
            link_repo = get_link_repository(session)
            chat_link_repo = get_chat_link_repository(session)

            if action == "register_chat":
                await chat_repo.register_chat(chat_id)  # type:ignore[arg-type]
                response.setdefault("status", "ok")

            elif action == "unregister_chat":
                await chat_repo.delete_chat(chat_id)  # type:ignore[arg-type]
                response.setdefault("status", "ok")

            elif action == "list_links":
                links = await chat_link_repo.list(chat_id)  # type:ignore[arg-type]
                if not links:
                    response.update(ListLinksResponse(links=[], size=0).model_dump())
                    return response

                current_list_links = []
                for link in links:
                    link_resp_link = LinkResponse(
                        id=chat_id,
                        url=link.url,
                        tags=link.tags,
                        filters=link.filters,
                        last_updated=link.last_updated,
                    )
                    current_list_links.append(link_resp_link)

                lr = ListLinksResponse(links=current_list_links, size=len(current_list_links))
                response.update(lr.model_dump())

            elif action == "add_link":
                link = msg_value["link"]
                tags = msg_value.get("tags", [])
                filters = msg_value.get("filters", [])
                link_schema = LinkSchema(url=link, tags=tags, filters=filters)
                new = await link_repo.add(chat_id, link_schema)  # type:ignore[arg-type]
                new.last_updated = new.last_updated
                response.update(LinkResponse.model_dump(new))

            elif action == "remove_link":
                link = msg_value["link"]
                removed = await link_repo.remove(chat_id, link)  # type:ignore[arg-type]
                if removed[0]:
                    removed_link = removed[1]
                    removed_link.last_updated = (  # type:ignore[union-attr]
                        removed_link.last_updated  # type:ignore[arg-type, union-attr]
                    )  # type:ignore[arg-type, union-attr]
                    response.update(LinkResponse.model_dump(removed_link))  # type:ignore[arg-type]
                else:
                    response.update({"action": "remove_link", "details": "False"})

            else:
                raise ValueError(f"Unknown action {action}")  # noqa: TRY301

    except Exception as exc:  # noqa: BLE001
        err = ApiErrorResponse(code="SERVER_ERROR", description=str(exc))
        response = {"correlation_id": corr_id, "error": err.model_dump()}
    return response


async def kafka_loop() -> None:
    consumer = Consumer(_consumer_conf)
    producer = Producer(_producer_conf)
    consumer.subscribe([kafka_settings.kafka_scrapper_req_topic])

    loop = asyncio.get_event_loop()
    while True:
        msg = await loop.run_in_executor(None, consumer.poll, 1.0)
        if msg is None:
            continue
        if msg.error():
            if msg.error().code() != KafkaError._PARTITION_EOF:  # noqa: SLF001
                logger.error("Kafka error: %s", msg.error())
            continue

        try:
            payload = json.loads(msg.value())
            resp = await handle_request(payload)
            headers = [("correlation_id", resp["correlation_id"])]

            resp = ensure_no_datetimes(resp)

            producer.produce(
                kafka_settings.kafka_scrapper_rep_topic,
                value=json.dumps(resp),
                headers=headers,
            )
        except json.JSONDecodeError:
            logger.exception("Failed to decode message, sending to DLQ")
            producer.produce(kafka_settings.kafka_dlq_topic, value=msg.value())
        except Exception:  # noqa: BLE001
            traceback.print_exc()
        finally:
            await loop.run_in_executor(None, producer.flush)

    consumer.close()
