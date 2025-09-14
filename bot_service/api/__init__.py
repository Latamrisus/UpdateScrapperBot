# ruff: noqa: N999

from bot_service.api.ping import ping_router
from bot_service.api.updates import router

__all__ = ("ping_router", "router")
