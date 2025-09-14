from unittest.mock import MagicMock

import pytest

from scrapper_service.api.ping import ping_handler


@pytest.mark.asyncio
async def test_ping_handler() -> None:
    request_mock = MagicMock()
    response = await ping_handler(request_mock)
    assert response == {"pong": "ok"}
