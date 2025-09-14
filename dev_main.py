import asyncio
import logging

from bot_service.main import main as bot_main
from common.log_setup import setup_logger
from scrapper_service.main import main as scrapper_main

logger = setup_logger(name="my_app", level=logging.DEBUG)


async def main() -> None:
    try:
        await asyncio.gather(scrapper_main(), bot_main())
    except Exception:
        logger.exception("An error occurred while running services")
        raise


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.info("Shutdown requested by user.")
