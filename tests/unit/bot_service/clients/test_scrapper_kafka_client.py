import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from confluent_kafka import KafkaError

from bot_service.clients.scrapper_kafka_client import ScrapperKafkaClient
from common.schemas.schemas import LinkResponse

@pytest_asyncio.fixture
def event_loop():
    loop = asyncio.new_event_loop()
    try:
        yield loop
    finally:
        loop.close()


@pytest.fixture
def producer_mock():
    return MagicMock()


@pytest.fixture
def consumer_mock():
    return MagicMock()


@pytest_asyncio.fixture
async def client(event_loop, producer_mock, consumer_mock):
    async def _immediate(executor, func, *args):
        return func(*args)

    patch_run_exec = patch.object(
        event_loop,
        "run_in_executor",
        AsyncMock(side_effect=_immediate),
    )
    patch_get_loop = patch(
        "bot_service.clients.scrapper_kafka_client.asyncio.get_event_loop",
        return_value=event_loop,
    )
    patch_get_running = patch(
        "bot_service.clients.scrapper_kafka_client.asyncio.get_running_loop",
        return_value=event_loop,
    )
    for p in (patch_run_exec, patch_get_loop, patch_get_running):
        p.start()

    try:
        yield ScrapperKafkaClient(
            producer=producer_mock,
            consumer=consumer_mock,
            req_topic="req_topic",
            reply_topic="reply_topic",
            timeout=0.1,
        )
    finally:
        for p in (patch_run_exec, patch_get_loop, patch_get_running):
            p.stop()


@pytest.mark.asyncio
async def test_rpc_success(client, producer_mock, consumer_mock):
    corr_id = "corr"
    with patch("uuid.uuid4", return_value=corr_id):
        msg = MagicMock()
        msg.value.return_value = json.dumps({"correlation_id": corr_id, "status": "ok"})
        msg.error.return_value = None
        consumer_mock.poll.return_value = msg

        resp = await client._rpc({"action": "test"})
        assert resp["status"] == "ok"
        producer_mock.produce.assert_called_once()
        producer_mock.flush.assert_called_once()


@pytest.mark.asyncio
async def test_rpc_timeout(client, consumer_mock):
    consumer_mock.poll.return_value = None
    with pytest.raises(TimeoutError):
        await client._rpc({"action": "test"})


@pytest.mark.asyncio
async def test_rpc_kafka_error(client, consumer_mock):
    err = MagicMock()
    err.code.return_value = KafkaError._FAIL
    bad = MagicMock()
    bad.error.return_value = err
    consumer_mock.poll.return_value = bad

    with pytest.raises(RuntimeError):
        await client._rpc({"action": "test"})


@pytest.mark.asyncio
async def test_rpc_kafka_error_partition_eof(client, consumer_mock):
    corr_id = "corr"
    with patch("uuid.uuid4", return_value=corr_id):
        eof_err = MagicMock()
        eof_err.code.return_value = KafkaError._PARTITION_EOF
        msg_err = MagicMock()
        msg_err.error.return_value = eof_err

        ok = MagicMock()
        ok.value.return_value = json.dumps({"correlation_id": corr_id, "status": "ok"})
        ok.error.return_value = None

        consumer_mock.poll.side_effect = [msg_err, ok]

        resp = await client._rpc({"action": "test"})
        assert resp["status"] == "ok"
        assert consumer_mock.poll.call_count == 2


@pytest.mark.asyncio
async def test_rpc_no_correlation_id_match(client, consumer_mock):
    corr_id = "corr"
    with patch("uuid.uuid4", return_value=corr_id):
        wrong = MagicMock()
        wrong.value.return_value = json.dumps({"correlation_id": "other", "status": "ok"})
        wrong.error.return_value = None
        consumer_mock.poll.return_value = wrong

        with pytest.raises(TimeoutError):
            await client._rpc({"action": "test"})


@pytest.mark.asyncio
async def test_register_chat(client):
    with patch.object(client, "_rpc", new_callable=AsyncMock) as rpc:
        await client.register_chat(123)
        rpc.assert_called_once_with({"action": "register_chat", "chat_id": 123})


@pytest.mark.asyncio
async def test_unregister_chat(client):
    with patch.object(client, "_rpc", new_callable=AsyncMock) as rpc:
        await client.unregister_chat(123)
        rpc.assert_called_once_with({"action": "unregister_chat", "chat_id": 123})


@pytest.mark.asyncio
async def test_list_links_success(client):
    with patch.object(client, "_rpc", new_callable=AsyncMock) as rpc:
        rpc.return_value = {"links": [{"id": 1, "url": "http://example.com"}]}
        res = await client.list_links(123)

        rpc.assert_called_once_with({"action": "list_links", "chat_id": 123})
        assert len(res) == 1
        assert isinstance(res[0], LinkResponse)
        assert str(res[0].url) == "http://example.com"


@pytest.mark.asyncio
async def test_list_links_empty(client):
    with patch.object(client, "_rpc", new_callable=AsyncMock) as rpc:
        rpc.return_value = {"links": []}
        res = await client.list_links(123)
        assert res == []


@pytest.mark.asyncio
async def test_list_links_no_key(client):
    with patch.object(client, "_rpc", new_callable=AsyncMock) as rpc:
        rpc.return_value = {}
        res = await client.list_links(123)
        assert res == []


@pytest.mark.asyncio
async def test_add_link(client):
    with patch.object(client, "_rpc", new_callable=AsyncMock) as rpc:
        rpc.return_value = LinkResponse(id=1, url="http://example.com")
        res = await client.add_link(123, "http://example.com", ["tag"], ["flt"])
        assert isinstance(res, LinkResponse)


@pytest.mark.asyncio
async def test_remove_link(client):
    with patch.object(client, "_rpc", new_callable=AsyncMock) as rpc:
        rpc.return_value = LinkResponse(id=1, url="http://example.com")
        res = await client.remove_link(123, "http://example.com")
        assert isinstance(res, LinkResponse)
