from fastapi import APIRouter, Request

ping_router = APIRouter(tags=["Ping"])


@ping_router.get("/ping", response_model=None)
async def ping_handler(
    _: Request,
) -> dict[str, str]:
    return {"pong": "ok"}  # :TODO: add healthz check in docker-compose
