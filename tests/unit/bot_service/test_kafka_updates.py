import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from confluent_kafka import KafkaError

from bot_service.kafka_updates import run_kafka_updater
from common.schemas.schemas import LinkUpdate
from common.settings.kafka import kafka_settings


@pytest_asyncio.fixture
def event_loop():
    loop = asyncio.new_event_loop()
    try:
        yield loop
    finally:
        loop.close()


@pytest.fixture
def mock_kafka(event_loop):
    with patch("bot_service.kafka_updates.Consumer") as MockConsumer, \
         patch("bot_service.kafka_updates.Producer") as MockProducer:

        consumer = MockConsumer.return_value
        producer = MockProducer.return_value

        msg = MagicMock()
        msg.error.return_value = None
        consumer.poll.side_effect = [msg, asyncio.CancelledError]

        async def _immediate(_, func, *args):
            return func(*args)

        with patch.object(
            event_loop,
            "run_in_executor",
            AsyncMock(side_effect=_immediate),
        ) as mock_run_exec, patch(
            "bot_service.kafka_updates.asyncio.get_event_loop",
            return_value=event_loop,
        ):
            yield {
                "consumer": consumer,
                "producer": producer,
                "message": msg,
                "run_exec": mock_run_exec,
            }


@pytest.fixture
def mock_client():
    return AsyncMock()


@pytest.mark.asyncio
async def test_run_kafka_updater_success(mock_kafka, mock_client):
    update = LinkUpdate.model_validate({
        "id": 1,
        "url": "http://example.com",
        "description": "New update!",
        "tg_chat_ids": [123, 456],
    })
    mock_kafka["message"].value.return_value = update.model_dump_json()

    with pytest.raises(asyncio.CancelledError):
        await run_kafka_updater(mock_client)

    mock_kafka["consumer"].subscribe.assert_called_once_with(
        [kafka_settings.kafka_bot_topic],
    )
    assert mock_kafka["run_exec"].call_count == 2

    expected_text = f"📢 Обновление: {update.description or ''}\n"
    mock_client.send_message.assert_any_call(123, expected_text)
    mock_client.send_message.assert_any_call(456, expected_text)
    assert mock_client.send_message.call_count == 2
    mock_kafka["producer"].produce.assert_not_called()


@pytest.mark.asyncio
async def test_run_kafka_updater_no_message(mock_kafka, mock_client):
    with patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        mock_kafka["consumer"].poll.side_effect = [None, asyncio.CancelledError]

        with pytest.raises(asyncio.CancelledError):
            await run_kafka_updater(mock_client)

        assert mock_kafka["run_exec"].call_count == 2
        mock_sleep.assert_called_once_with(1)
        mock_client.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_run_kafka_updater_kafka_error(mock_kafka, mock_client):
    kafka_err = MagicMock()
    kafka_err.code.return_value = KafkaError._FAIL
    mock_kafka["message"].error.return_value = kafka_err

    with patch("bot_service.kafka_updates.logger") as mock_logger:
        with pytest.raises(asyncio.CancelledError):
            await run_kafka_updater(mock_client)

        assert mock_kafka["run_exec"].call_count == 2
        mock_logger.error.assert_called_once_with("Kafka error: %s", kafka_err)
        mock_client.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_run_kafka_updater_json_error(mock_kafka, mock_client):
    invalid_json = "not a valid json"
    mock_kafka["message"].value.return_value = invalid_json

    with patch("bot_service.kafka_updates.logger") as mock_logger:
        with pytest.raises(asyncio.CancelledError):
            await run_kafka_updater(mock_client)

    mock_logger.exception.assert_called_once_with(
        "Failed to process message, sending to DLQ",
    )
    mock_kafka["producer"].produce.assert_called_once_with(
        kafka_settings.kafka_dlq_topic,
        value=invalid_json,
    )
    assert mock_kafka["run_exec"].call_count == 3


@pytest.mark.asyncio
async def test_run_kafka_updater_generic_exception(mock_kafka, mock_client):
    update = LinkUpdate.model_validate({
        "id": 1,
        "url": "http://example.com",
        "description": "New update!",
        "tg_chat_ids": [123],
    })
    mock_kafka["message"].value.return_value = update.model_dump_json()

    mock_client.send_message.side_effect = Exception("Something went wrong")

    with patch("bot_service.kafka_updates.logger") as mock_logger, \
         patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        with pytest.raises(asyncio.CancelledError):
            await run_kafka_updater(mock_client)

    mock_logger.exception.assert_called_once_with("Error in kafka updater")
    mock_sleep.assert_called_once_with(5)
    mock_kafka["producer"].produce.assert_not_called()
