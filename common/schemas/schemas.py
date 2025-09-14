from pydantic import BaseModel, Field


class ApiErrorResponse(BaseModel):
    description: str
    code: str
    exception_name: str | None = None
    exception_message: str | None = None
    stacktrace: list[str] | None = None


class LinkUpdate(BaseModel):
    id: int
    url: str
    description: str | None = None
    tg_chat_ids: list[int]


class LinkResponse(BaseModel):
    id: int
    url: str
    tags: list[str] = Field(default_factory=list)
    filters: list[str] = Field(default_factory=list)


class AddLinkRequest(BaseModel):
    link: str
    tags: list[str] = Field(default_factory=list)
    filters: list[str] = Field(default_factory=list)


class RemoveLinkRequest(BaseModel):
    link: str


class ListLinksResponse(BaseModel):
    links: list[LinkResponse]
    size: int
