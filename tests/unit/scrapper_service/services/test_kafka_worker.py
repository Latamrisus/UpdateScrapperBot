import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from confluent_kafka import KafkaError
from confluent_kafka.cimpl import NewTopic

from common.models.link_schema import LinkSchema
from common.schemas.schemas import ApiErrorResponse, LinkResponse, ListLinksResponse
from scrapper_service.services.kafka_worker import (
    _consumer_conf,
    _producer_conf,
    ensure_topics_exist,
    handle_request,
    kafka_loop,
)


@pytest.fixture
def mock_session():
    return MagicMock()


@pytest.fixture
def mock_chat_repo():
    return AsyncMock()


@pytest.fixture
def mock_link_repo():
    return AsyncMock()


@pytest.fixture
def mock_chat_link_repo():
    return AsyncMock()


@pytest.fixture(autouse=True)
def mock_db_dependencies(mock_session, mock_chat_repo, mock_link_repo, mock_chat_link_repo):
    @asynccontextmanager
    async def mock_get_session_context():
        yield mock_session

    with patch(
        "scrapper_service.services.kafka_worker.get_session_context",
        side_effect=mock_get_session_context,
    ), patch(
        "scrapper_service.services.kafka_worker.get_chat_repository", return_value=mock_chat_repo
    ), patch(
        "scrapper_service.services.kafka_worker.get_link_repository", return_value=mock_link_repo
    ), patch(
        "scrapper_service.services.kafka_worker.get_chat_link_repository",
        return_value=mock_chat_link_repo,
    ):
        yield


@patch("scrapper_service.services.kafka_worker.AdminClient")
def test_ensure_topics_exist(mock_admin_client_cls):
    mock_admin_client = MagicMock()
    mock_admin_client_cls.return_value = mock_admin_client

    bootstrap_servers = "kafka:9092"
    topics = ["topic1", "topic2"]

    mock_future = MagicMock()
    mock_admin_client.create_topics.return_value = {t: mock_future for t in topics}

    ensure_topics_exist(bootstrap_servers, topics)

    mock_admin_client_cls.assert_called_once_with({"bootstrap.servers": bootstrap_servers})

    call_args = mock_admin_client.create_topics.call_args[0][0]
    assert len(call_args) == len(topics)
    for called_topic, expected_topic_name in zip(call_args, topics):
        assert called_topic.topic == expected_topic_name
        assert called_topic.num_partitions == 1
        assert called_topic.replication_factor == 1

    assert mock_future.result.call_count == len(topics)


@patch("scrapper_service.services.kafka_worker.AdminClient")
def test_ensure_topics_exist_with_error(mock_admin_client_cls):
    mock_admin_client = MagicMock()
    mock_admin_client_cls.return_value = mock_admin_client

    bootstrap_servers = "kafka:9092"
    topics = ["topic1", "topic2"]

    mock_future1 = MagicMock()
    mock_future2 = MagicMock()
    mock_future2.result.side_effect = Exception("Topic already exists")
    mock_admin_client.create_topics.return_value = {"topic1": mock_future1, "topic2": mock_future2}

    try:
        ensure_topics_exist(bootstrap_servers, topics)
    except Exception as e:
        pytest.fail(f"ensure_topics_exist raised an exception unexpectedly: {e}")

    mock_future1.result.assert_called_once()
    mock_future2.result.assert_called_once()


@pytest.mark.asyncio
async def test_handle_request_register_chat(mock_chat_repo):
    msg = {"action": "register_chat", "chat_id": 123, "correlation_id": "corr1"}
    response = await handle_request(msg)
    mock_chat_repo.register_chat.assert_awaited_once_with(123)
    assert response == {"correlation_id": "corr1", "status": "ok"}


@pytest.mark.asyncio
async def test_handle_request_unregister_chat(mock_chat_repo):
    msg = {"action": "unregister_chat", "chat_id": 123, "correlation_id": "corr2"}
    response = await handle_request(msg)
    mock_chat_repo.delete_chat.assert_awaited_once_with(123)
    assert response == {"correlation_id": "corr2", "status": "ok"}


@pytest.mark.asyncio
async def test_handle_request_list_links_empty(mock_chat_link_repo):
    mock_chat_link_repo.list.return_value = []
    msg = {"action": "list_links", "chat_id": 123, "correlation_id": "corr3"}
    response = await handle_request(msg)
    mock_chat_link_repo.list.assert_awaited_once_with(123)
    assert response["correlation_id"] == "corr3"
    assert response["links"] == []
    assert response["size"] == 0


@pytest.mark.asyncio
async def test_handle_request_list_links_with_data(mock_chat_link_repo):
    now = datetime.now()
    mock_link = MagicMock()
    mock_link.url = "http://a.com"
    mock_link.tags = ["tag1"]
    mock_link.filters = []
    mock_link.last_updated = now

    mock_chat_link_repo.list.return_value = [mock_link]

    msg = {"action": "list_links", "chat_id": 123, "correlation_id": "corr4"}
    response = await handle_request(msg)

    expected_link_response = LinkResponse(
        id=123, url="http://a.com", tags=["tag1"], filters=[], last_updated=now
    )
    expected_response = ListLinksResponse(links=[expected_link_response], size=1)

    assert response["correlation_id"] == "corr4"
    assert response["size"] == 1
    assert len(response["links"]) == 1
    assert response["links"][0]["url"] == "http://a.com"


@pytest.mark.asyncio
async def test_handle_request_add_link(mock_link_repo):
    now = datetime.now()
    added_link = LinkSchema(url="http://b.com", tags=["t"], filters=[])
    added_link.last_updated = now
    mock_link_repo.add.return_value = added_link

    msg = {
        "action": "add_link",
        "chat_id": 123,
        "link": "http://b.com",
        "tags": ["t"],
        "filters": [],
        "correlation_id": "corr5",
    }

    response = await handle_request(msg)
    mock_link_repo.add.assert_awaited_once()
    assert response["url"] == "http://b.com"
    assert response["correlation_id"] == "corr5"


@pytest.mark.asyncio
async def test_handle_request_remove_link_found(mock_link_repo):
    now = datetime.now()
    removed_link = LinkSchema(url="http://c.com")
    removed_link.last_updated = now
    mock_link_repo.remove.return_value = (True, removed_link)

    msg = {
        "action": "remove_link",
        "chat_id": 123,
        "link": "http://c.com",
        "correlation_id": "corr6",
    }
    response = await handle_request(msg)
    mock_link_repo.remove.assert_awaited_once_with(123, "http://c.com")
    assert response["correlation_id"] == "corr6"
    assert response["url"] == "http://c.com"


@pytest.mark.asyncio
async def test_handle_request_remove_link_not_found(mock_link_repo):
    mock_link_repo.remove.return_value = (False, None)
    msg = {
        "action": "remove_link",
        "chat_id": 123,
        "link": "http://d.com",
        "correlation_id": "corr7",
    }
    response = await handle_request(msg)
    assert response == {
        "correlation_id": "corr7",
        "action": "remove_link",
        "details": "False",
    }


@pytest.mark.asyncio
async def test_handle_request_unknown_action():
    msg = {"action": "unknown", "chat_id": 123, "correlation_id": "corr8"}
    response = await handle_request(msg)
    assert response["correlation_id"] == "corr8"
    assert response["error"]["code"] == "SERVER_ERROR"
    assert "Unknown action unknown" in response["error"]["description"]


@pytest.mark.asyncio
async def test_handle_request_exception(mock_chat_repo):
    mock_chat_repo.register_chat.side_effect = Exception("DB error")
    msg = {"action": "register_chat", "chat_id": 123, "correlation_id": "corr9"}
    response = await handle_request(msg)
    assert response["correlation_id"] == "corr9"
    assert response["error"]["code"] == "SERVER_ERROR"
    assert response["error"]["description"] == "DB error"


StopTest = type("StopTest", (Exception,), {})


@pytest.fixture
def mock_kafka_settings():
    with patch("scrapper_service.services.kafka_worker.kafka_settings") as mock_settings:
        mock_settings.kafka_bootstrap_servers = "mock_server"
        mock_settings.kafka_scrapper_req_topic = "req_topic"
        mock_settings.kafka_scrapper_rep_topic = "rep_topic"
        mock_settings.kafka_dlq_topic = "dlq_topic"
        yield mock_settings


@pytest.fixture
def mock_consumer(mock_kafka_settings):
    with patch("scrapper_service.services.kafka_worker.Consumer") as m:
        yield m.return_value


@pytest.fixture
def mock_producer(mock_kafka_settings):
    with patch("scrapper_service.services.kafka_worker.Producer") as m:
        yield m.return_value


@pytest.fixture
def mock_handle_request():
    with patch(
        "scrapper_service.services.kafka_worker.handle_request", new_callable=AsyncMock
    ) as m:
        yield m


@pytest.fixture(autouse=True)
def mock_event_loop():
    loop = asyncio.get_event_loop()
    with patch("asyncio.get_event_loop", return_value=loop):
        yield loop


@pytest.mark.asyncio
async def test_kafka_loop_happy_path(
    mock_consumer, mock_producer, mock_handle_request, mock_kafka_settings
):
    mock_msg = MagicMock()
    mock_msg.error.return_value = None
    mock_msg.value.return_value = b'{"key": "value"}'

    mock_handle_request.return_value = {"correlation_id": "corr1"}

    mock_consumer.poll.side_effect = [mock_msg, StopTest]

    with patch(
        "scrapper_service.services.kafka_worker.ensure_no_datetimes"
    ) as mock_ensure, patch("json.dumps") as mock_dumps:
        mock_ensure.return_value = {"correlation_id": "corr1", "processed": True}
        mock_dumps.return_value = '{"correlation_id": "corr1", "processed": True}'
        with pytest.raises(StopTest):
            await kafka_loop()

    mock_consumer.subscribe.assert_called_once_with([mock_kafka_settings.kafka_scrapper_req_topic])
    mock_handle_request.assert_awaited_once_with({"key": "value"})
    mock_producer.produce.assert_called_once_with(
        mock_kafka_settings.kafka_scrapper_rep_topic,
        value='{"correlation_id": "corr1", "processed": True}',
        headers=[("correlation_id", "corr1")],
    )
    mock_producer.flush.assert_called_once()


@pytest.mark.asyncio
async def test_kafka_loop_no_message(mock_consumer):
    mock_consumer.poll.side_effect = [None, StopTest]
    with pytest.raises(StopTest):
        await kafka_loop()
    # No other functions should be called
    assert mock_consumer.poll.call_count == 2


@pytest.mark.asyncio
async def test_kafka_loop_partition_eof(mock_consumer):
    mock_msg = MagicMock()
    kafka_err = KafkaError(KafkaError._PARTITION_EOF)
    mock_msg.error.return_value = kafka_err

    mock_consumer.poll.side_effect = [mock_msg, StopTest]
    with pytest.raises(StopTest):
        await kafka_loop()
    assert mock_consumer.poll.call_count == 2


@pytest.mark.asyncio
@patch("scrapper_service.services.kafka_worker.logger")
async def test_kafka_loop_kafka_error(mock_logger, mock_consumer):
    mock_msg = MagicMock()
    kafka_err = KafkaError(KafkaError.UNKNOWN)
    mock_msg.error.return_value = kafka_err

    mock_consumer.poll.side_effect = [mock_msg, StopTest]
    with pytest.raises(StopTest):
        await kafka_loop()
    mock_logger.error.assert_called_once_with("Kafka error: %s", kafka_err)


@pytest.mark.asyncio
@patch("scrapper_service.services.kafka_worker.logger")
async def test_kafka_loop_json_decode_error(mock_logger, mock_consumer, mock_producer):
    mock_msg = MagicMock()
    mock_msg.error.return_value = None
    mock_msg.value.return_value = b"not a json"

    mock_consumer.poll.side_effect = [mock_msg, StopTest]

    with pytest.raises(StopTest):
        await kafka_loop()

    mock_logger.exception.assert_called_once_with("Failed to decode message, sending to DLQ")
    mock_producer.produce.assert_called_once_with(
        "dlq_topic", value=b"not a json"
    )
    mock_producer.flush.assert_called_once()


@pytest.mark.asyncio
@patch("traceback.print_exc")
async def test_kafka_loop_general_exception(
    mock_print_exc, mock_consumer, mock_producer, mock_handle_request
):
    mock_msg = MagicMock()
    mock_msg.error.return_value = None
    mock_msg.value.return_value = b'{"key": "value"}'

    mock_handle_request.side_effect = Exception("Something broke")
    mock_consumer.poll.side_effect = [mock_msg, StopTest]

    with pytest.raises(StopTest):
        await kafka_loop()

    mock_print_exc.assert_called_once()
    mock_producer.flush.assert_called_once()
