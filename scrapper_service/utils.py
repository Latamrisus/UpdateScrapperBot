from datetime import datetime, timezone
from typing import Any


def make_integer_from_datetime(timestamp: datetime | None = None) -> int:
    if not timestamp:
        timestamp = datetime.now(timezone.utc)
    elif timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    else:
        timestamp = timestamp.astimezone(timezone.utc)
    return int(timestamp.timestamp() * 1000)


def ensure_no_datetimes(obj: dict[str, Any]) -> dict[str, Any]:
    for k, v in obj.items():
        if isinstance(v, datetime):
            obj[k] = make_integer_from_datetime(v)
    return obj
