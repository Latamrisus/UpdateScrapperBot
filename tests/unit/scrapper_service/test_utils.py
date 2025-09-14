import time
from datetime import datetime, timedelta, timezone

from scrapper_service.utils import ensure_no_datetimes, make_integer_from_datetime


def test_make_integer_from_datetime_none() -> None:
    now_ts = int(time.time() * 1000)
    res = make_integer_from_datetime()
    assert abs(res - now_ts) < 1000


def test_make_integer_from_datetime_naive() -> None:
    naive_dt = datetime(2023, 1, 1, 12, 0, 0)
    expected_ts = int(naive_dt.replace(tzinfo=timezone.utc).timestamp() * 1000)
    assert make_integer_from_datetime(naive_dt) == expected_ts


def test_make_integer_from_datetime_aware_utc() -> None:
    aware_dt_utc = datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    expected_ts = int(aware_dt_utc.timestamp() * 1000)
    assert make_integer_from_datetime(aware_dt_utc) == expected_ts


def test_make_integer_from_datetime_aware_other_tz() -> None:
    other_tz = timezone(timedelta(hours=-5))
    aware_dt_other_tz = datetime(2023, 1, 1, 7, 0, 0, tzinfo=other_tz)
    expected_ts = int(datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
    assert make_integer_from_datetime(aware_dt_other_tz) == expected_ts


def test_ensure_no_datetimes_with_datetimes() -> None:
    dt1 = datetime(2023, 1, 1, 12, 0, 0)
    dt2 = datetime(2024, 2, 2, 12, 0, 0, tzinfo=timezone.utc)
    input_dict = {"key1": "value1", "timestamp1": dt1, "timestamp2": dt2, "key2": 123}
    expected_dict = {
        "key1": "value1",
        "timestamp1": make_integer_from_datetime(dt1),
        "timestamp2": make_integer_from_datetime(dt2),
        "key2": 123,
    }
    assert ensure_no_datetimes(input_dict) == expected_dict


def test_ensure_no_datetimes_without_datetimes() -> None:
    input_dict = {"key1": "value1", "key2": 123}
    expected_dict = input_dict.copy()
    assert ensure_no_datetimes(input_dict) == expected_dict


def test_ensure_no_datetimes_empty_dict() -> None:
    assert ensure_no_datetimes({}) == {}
