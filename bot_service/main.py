import asyncio
import logging
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import AsyncExitStack, asynccontextmanager, suppress

import uvicorn
from fastapi import FastAPI
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.requests import Request
from starlette.responses import Response
from telethon.errors.rpcerrorlist import ApiIdInvalidError

from bot_service.api import ping_router, router
from bot_service.bot_init import client
from bot_service.kafka_updates import run_kafka_updater
from common.clients.factory import get_scrapper_client
from common.log_setup import setup_logger
from common.settings.app import app_settings
from common.settings.kafka import kafka_settings
from scrapper_service.services.kafka_worker import ensure_topics_exist

logger = setup_logger(name="my_app", level=logging.DEBUG)


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> Response:
    logger.exception("Invalid request data: %s", exc)
    return await request_validation_exception_handler(request, exc)


@asynccontextmanager
async def default_lifespan(application: FastAPI) -> AsyncIterator[None]:
    logger.debug("Running application lifespan ...")

    loop = asyncio.get_event_loop()
    loop.set_default_executor(
        ThreadPoolExecutor(
            max_workers=4,
        ),
    )

    async with AsyncExitStack() as stack:
        try:
            if app_settings.message_transport == "kafka":
                ensure_topics_exist(
                    kafka_settings.kafka_bootstrap_servers,
                    [
                        kafka_settings.kafka_bot_topic,
                        kafka_settings.kafka_scrapper_req_topic,
                        kafka_settings.kafka_scrapper_rep_topic,
                    ],
                )
            application.state.scrapper_client = get_scrapper_client()
            application.client = await stack.enter_async_context(client)  # type: ignore[attr-defined]

            if app_settings.message_transport == "kafka":
                kafka_task = asyncio.create_task(
                    run_kafka_updater(application.client),  # type:ignore[attr-defined]
                )
                application.state.kafka_task = kafka_task

        except ApiIdInvalidError:
            logger.info("Working without telegram client inside.")
        yield
        if app_settings.message_transport == "kafka" and hasattr(application.state, "kafka_task"):
            application.state.kafka_task.cancel()
            with suppress(asyncio.CancelledError):
                await application.state.kafka_task
        await stack.aclose()
        if hasattr(application.state, "scrapper_client"):
            await application.state.scrapper_client.aclose()

    await loop.shutdown_default_executor()


app = FastAPI(
    title="telegram_bot_app",
    lifespan=default_lifespan,
)

app.exception_handler(RequestValidationError)(validation_exception_handler)

app.include_router(router=ping_router, prefix="/api/v1")
app.include_router(router=router, prefix="/api/v1")

app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def serve_bot_api() -> None:
    cfg = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=8000,
        loop="asyncio",
        log_level="info",
    )
    await uvicorn.Server(cfg).serve()


async def main() -> None:
    await serve_bot_api()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("shutdown")
