from typing import Literal

from pydantic import Field

from .base import BaseAppSettings


class ApplicationSettings(BaseAppSettings):
    database_access_type: Literal["ORM", "SQL"] = Field("ORM", alias="ACCESS_TYPE")
    message_transport: Literal["http", "kafka"] = Field("http")
    use_redis: bool = Field(False)
    redis_url: str = Field("redis://redis:6379/0")
    list_cache_ttl_seconds: int = Field(300)


app_settings = ApplicationSettings()
