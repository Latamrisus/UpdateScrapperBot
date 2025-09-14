import asyncio
import logging
from contextlib import suppress

import uvicorn
from fastapi import FastAPI
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from starlette.requests import Request
from starlette.responses import Response

from common.clients.factory import get_bot_client
from common.log_setup import setup_logger
from common.settings.kafka import kafka_settings
from scrapper_service.api.links import router
from scrapper_service.api.ping import ping_router
from scrapper_service.api.tg_chat import tg_chat_router
from scrapper_service.scheduler import Scheduler
from scrapper_service.services.kafka_worker import ensure_topics_exist, kafka_loop

logger = setup_logger(name="my_app", level=logging.DEBUG)


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> Response:
    logger.exception("Invalid request data: %s", exc)
    return await request_validation_exception_handler(request, exc)


app = FastAPI(title="Scrapper-Api")

app.include_router(router=ping_router, prefix="/api/v1")
app.include_router(router=tg_chat_router, prefix="/api/v1")
app.include_router(router=router, prefix="/api/v1")

scheduler = Scheduler(bot_client=get_bot_client())


@app.on_event("startup")
async def _init() -> None:
    ensure_topics_exist(
        kafka_settings.kafka_bootstrap_servers,
        [
            kafka_settings.kafka_bot_topic,
            kafka_settings.kafka_scrapper_req_topic,
            kafka_settings.kafka_scrapper_rep_topic,
        ],
    )
    app.state.kafka_task = asyncio.create_task(kafka_loop())


@app.on_event("shutdown")
async def _close() -> None:
    await scheduler.shutdown()
    app.state.kafka_task.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.kafka_task


async def serve_scrapper_api() -> None:
    cfg = uvicorn.Config(
        app,
        host="0.0.0.0",
        port=8001,
        loop="asyncio",
        log_level="info",
    )
    await uvicorn.Server(cfg).serve()


async def main() -> None:
    await asyncio.gather(serve_scrapper_api(), scheduler.run_forever())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("shutdown")
