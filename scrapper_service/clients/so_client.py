import datetime as dt
import logging
from typing import Literal

import httpx
import pydantic

logger = logging.getLogger(__name__)


class SOUpdate(pydantic.BaseModel):
    question_title: str
    user: str
    created_at: dt.datetime
    body: str
    url: str
    type: Literal["Answer", "Comment"]


class StackOverflowClient:
    def __init__(
        self,
        base_url: str = "https://api.stackexchange.com/2.3",
    ) -> None:
        self._http = httpx.AsyncClient(base_url=base_url, timeout=10)

    async def get_updates(
        self,
        question_id: int,
        since: dt.datetime,
    ) -> list[SOUpdate]:
        fromdate = int(since.timestamp())

        question_url = f"/questions/{question_id}?site=stackoverflow"
        try:
            q_resp = await self._http.get(question_url)
            q_resp.raise_for_status()
            question_title = q_resp.json()["items"][0]["title"]
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "so_fail_q",
                extra={"extra": {"q_id": question_id, "err": str(exc)}},
            )
            return []

        updates = []
        # Get new answers
        answers_url = f"/questions/{question_id}/answers"
        params = {
            "site": "stackoverflow",
            "fromdate": fromdate,
            "sort": "creation",
            "order": "asc",
            "filter": "withbody",
        }
        try:
            resp = await self._http.get(answers_url, params=params)  # type: ignore[arg-type]
            resp.raise_for_status()
            for item in resp.json()["items"]:
                updates.append(  # noqa: PERF401
                    SOUpdate(
                        question_title=question_title,
                        user=item["owner"]["display_name"],
                        created_at=dt.datetime.fromtimestamp(
                            item["creation_date"],
                            tz=dt.timezone.utc,
                        ),
                        body=item.get("body_markdown", ""),
                        url=item["link"],
                        type="Answer",
                    ),
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "so_fail_a",
                extra={"extra": {"q_id": question_id, "err": str(exc)}},
            )

        # Get new comments for question
        comments_url = f"/questions/{question_id}/comments"
        params = {
            "site": "stackoverflow",
            "fromdate": fromdate,
            "sort": "creation",
            "order": "asc",
            "filter": "withbody",
        }
        try:
            resp = await self._http.get(comments_url, params=params)  # type: ignore[arg-type]
            resp.raise_for_status()
            for item in resp.json()["items"]:
                updates.append(  # noqa: PERF401
                    SOUpdate(
                        question_title=question_title,
                        user=item["owner"]["display_name"],
                        created_at=dt.datetime.fromtimestamp(
                            item["creation_date"],
                            tz=dt.timezone.utc,
                        ),
                        body=item.get("body_markdown", ""),
                        url=item["link"],
                        type="Comment",
                    ),
                )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "so_fail_c",
                extra={"extra": {"q_id": question_id, "err": str(exc)}},
            )

        return updates

    async def aclose(self) -> None:
        await self._http.aclose()
