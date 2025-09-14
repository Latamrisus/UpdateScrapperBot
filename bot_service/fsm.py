import enum
from collections.abc import Iterator, MutableMapping
from typing import Any

STATE_KEY = "state"
DATA_KEY = "data"


class State(enum.StrEnum):
    IDLE = "idle"
    WAIT_LINK = "wait_link"
    WAIT_TAGS = "wait_tags"
    WAIT_FILTERS = "wait_filters"


class FSMStorage(MutableMapping[int, dict[Any, Any]]):
    def __init__(self) -> None:
        self._data: dict[int, dict[Any, Any]] = {}

    def __getitem__(self, key: int) -> dict[Any, Any]:
        return self._data.setdefault(key, {STATE_KEY: State.IDLE, DATA_KEY: {}})

    def __setitem__(self, key: int, value: dict[Any, Any]) -> None:
        self._data[key] = value

    def __delitem__(self, key: int) -> None:
        self._data.pop(key, None)

    def __iter__(self) -> Iterator[int]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)
