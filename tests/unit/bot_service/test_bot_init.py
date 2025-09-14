import asyncio
import unittest
from typing import NoReturn
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import pytest

import bot_service.bot_init as tc_module


class FakeSettings:
    def __init__(self) -> None:
        self.api_id = 99
        self.api_hash = "unittest_hash"
        self.token = "swaga"


class FakeFSM:
    pass


class FakeTelegramClient:
    def __init__(self, session_name, api_id, api_hash) -> None:
        self.session_name = session_name
        self.api_id = api_id
        self.api_hash = api_hash
        self.started = False
        self.disconnected = False

    async def start(self, bot_token: str | None = None) -> None:
        self.started = True

    async def disconnect(self) -> None:
        self.disconnected = True


class TestMakeRawClientCaching(unittest.TestCase):
    @patch("bot_service.bot_init.TGBotSettings", new=FakeSettings)
    @patch("bot_service.bot_init.FSMStorage", new=FakeFSM)
    @patch("bot_service.bot_init.TelegramClient", new=FakeTelegramClient)
    @patch("bot_service.bot_init.register_chat_id_handler")
    @patch("bot_service.bot_init.register_handlers")
    def test_make_raw_client_calls_and_caches(
        self, mock_register_handlers, mock_register_chat_id_handler,
    ) -> None:
        client1 = tc_module._make_raw_client()
        assert isinstance(client1, FakeTelegramClient)
        assert client1.session_name == "fastapi_bot_session"
        assert client1.api_id == 99
        assert client1.api_hash == "unittest_hash"

        mock_register_chat_id_handler.assert_called_once_with(client1)
        assert mock_register_handlers.call_count == 1
        args = mock_register_handlers.call_args[0]
        assert args[0] is client1
        assert isinstance(args[1], FakeFSM)

        id1 = id(client1)

        client2 = tc_module._make_raw_client()
        assert client1 is client2
        assert id(client2) == id1

        mock_register_chat_id_handler.assert_called_once()
        mock_register_handlers.assert_called_once()


class TestClientCM(IsolatedAsyncioTestCase):
    async def test_client_cm_normal(self) -> None:
        fake = FakeTelegramClient("X", 1, "h1")
        fake.started = False
        fake.disconnected = False

        def stub_make():
            return fake

        with patch.object(tc_module, "_make_raw_client", new=stub_make):
            async with tc_module._client_cm() as client:
                assert client is fake
                assert fake.started
                assert not fake.disconnected
            assert fake.disconnected

    async def test_client_cm_with_exception(self) -> NoReturn:
        fake = FakeTelegramClient("Y", 2, "h2")
        fake.started = False
        fake.disconnected = False

        def stub_make():
            return fake

        with patch.object(tc_module, "_make_raw_client", new=stub_make):
            with pytest.raises(ValueError):
                async with tc_module._client_cm():
                    assert fake.started
                    raise ValueError("boom")
            assert fake.disconnected


class TestGetTgClientAsync(unittest.TestCase):
    @patch("bot_service.bot_init._make_raw_client")
    def test_get_tg_client_returns(self, mock_make) -> None:
        sentinel = object()
        mock_make.return_value = sentinel

        result = asyncio.run(tc_module.get_tg_client())
        assert result is sentinel
