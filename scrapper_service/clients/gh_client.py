import datetime as dt
import logging
from typing import Literal

import httpx
import pydantic

logger = logging.getLogger(__name__)


class GHUpdate(pydantic.BaseModel):
    title: str
    user: str
    created_at: dt.datetime
    body: str
    url: str
    type: Literal["Issue", "Pull Request"]


class GitHubClient:
    def __init__(self, base_url: str = "https://api.github.com") -> None:
        self._base_url = base_url
        self._http = httpx.AsyncClient(base_url=base_url, timeout=10)

    async def get_updates(
        self,
        repo_full_name: str,
        since: dt.datetime,
    ) -> list[GHUpdate]:
        url = f"/repos/{repo_full_name}/issues"
        params = {"since": since.isoformat(), "state": "all", "sort": "created"}
        try:
            response = await self._http.get(url, params=params)
            logger.debug(
                "gh_request",
                extra={
                    "extra": {
                        "repo": repo_full_name,
                        "status": response.status_code,
                    },
                },
            )
            response.raise_for_status()
            updates = []
            for item in response.json():
                update_type = "Pull Request" if "pull_request" in item else "Issue"
                updates.append(
                    GHUpdate(
                        title=item["title"],
                        user=item["user"]["login"],
                        created_at=dt.datetime.fromisoformat(
                            item["created_at"].replace("Z", "+00:00"),
                        ),
                        body=item["body"] or "",
                        url=item["html_url"],
                        type=update_type,
                    ),
                )
            return updates  # noqa: TRY300
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "gh_fail",
                extra={"extra": {"repo": repo_full_name, "err": str(exc)}},
            )
            return []

    async def aclose(self) -> None:
        await self._http.aclose()
