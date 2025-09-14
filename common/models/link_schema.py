import datetime as dt
from urllib.parse import urlparse

from pydantic import BaseModel, Field


class LinkSchema(BaseModel):
    url: str
    tags: list[str] = Field(default_factory=list)
    filters: list[str] = Field(default_factory=list)
    description: str | None = None
    created_at: dt.datetime = Field(default_factory=lambda: dt.datetime.now(dt.UTC))
    last_checked: dt.datetime | None = None
    last_updated: dt.datetime | None = None

    def domain(self) -> str:
        return urlparse(self.url).netloc

    @classmethod
    def validate_url(cls, value: str) -> str:
        if not value.startswith("http://") and not value.startswith("https://"):
            raise ValueError("URL must start with http:// or https://")
        return value
