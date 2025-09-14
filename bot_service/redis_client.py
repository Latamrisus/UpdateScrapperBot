import redis.asyncio as redis

from common.settings.app import app_settings

redis_client = redis.from_url(app_settings.redis_url, decode_responses=True)  # type: ignore[no-untyped-call]
