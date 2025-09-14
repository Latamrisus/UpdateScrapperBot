from unittest.mock import AsyncMock, patch

import pytest

from dev_main import main


@pytest.mark.asyncio
@patch("dev_main.bot_main", new_callable=AsyncMock)
@patch("dev_main.scrapper_main", new_callable=AsyncMock)
async def test_main_runs_services(mock_scrapper_main, mock_bot_main) -> None:
    await main()
    mock_scrapper_main.assert_awaited_once()
    mock_bot_main.assert_awaited_once()


@pytest.mark.asyncio
@patch("dev_main.logger")
@patch("dev_main.bot_main", new_callable=AsyncMock)
@patch("dev_main.scrapper_main", new_callable=AsyncMock)
async def test_main_handles_exception(mock_scrapper_main, mock_bot_main, mock_logger) -> None:
    test_exception = ValueError("Service failed unexpectedly")
    mock_scrapper_main.side_effect = test_exception

    with pytest.raises(ValueError, match="Service failed unexpectedly"):
        await main()

    mock_scrapper_main.assert_awaited_once()
    mock_bot_main.assert_awaited_once()

    mock_logger.exception.assert_called_once_with(
        "An error occurred while running services",
    )
