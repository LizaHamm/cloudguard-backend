
from datetime import datetime, timedelta, timezone

import pytest

from app.ml.execution_repository import (
    COUNTER_FIELDS,
    PIPELINE_VERSION,
    execution_lock_key,
    latest_completed_window,
    validate_counters,
    validate_window,
)


START = datetime(
    2026, 12, 27, 9, 0,
    tzinfo=timezone.utc,
)

END = START + timedelta(minutes=5)


def test_completed_window():
    now = datetime(
        2026, 12, 27, 9, 6,
        tzinfo=timezone.utc,
    )

    assert latest_completed_window(now) == (
        START, END
    )


def test_late_log_delay():
    now = datetime(
        2026, 12, 27, 9, 5, 30,
        tzinfo=timezone.utc,
    )

    start, end = latest_completed_window(now)

    assert start == START - timedelta(minutes=5)
    assert end == START


def test_window_without_delay():
    assert latest_completed_window(
        END, delay_seconds=0
    ) == (START, END)


def test_midnight_boundary():
    now = datetime(
        2026, 12, 28, 0, 1,
        tzinfo=timezone.utc,
    )

    start, end = latest_completed_window(now)

    assert start.day == 27
    assert start.hour == 23
    assert start.minute == 55
    assert end.day == 28
    assert end.hour == 0


def test_timezone_required():
    with pytest.raises(ValueError):
        latest_completed_window(
            datetime(2026, 12, 27, 9, 6)
        )


def test_negative_delay():
    with pytest.raises(ValueError):
        latest_completed_window(
            END, delay_seconds=-1
        )


def test_valid_window():
    validate_window(START, END)


def test_invalid_duration():
    with pytest.raises(ValueError):
        validate_window(
            START,
            START + timedelta(minutes=10),
        )


def test_unaligned_window():
    with pytest.raises(ValueError):
        validate_window(
            START + timedelta(minutes=1),
            END + timedelta(minutes=1),
        )


def test_lock_key_is_deterministic():
    first = execution_lock_key(
        PIPELINE_VERSION, START, END, False
    )

    second = execution_lock_key(
        PIPELINE_VERSION, START, END, False
    )

    assert first == second


def test_synthetic_lock_is_separate():
    real = execution_lock_key(
        PIPELINE_VERSION, START, END, False
    )

    synthetic = execution_lock_key(
        PIPELINE_VERSION, START, END, True
    )

    assert real != synthetic


def test_pipeline_versions_are_separate():
    first = execution_lock_key(
        "1.0.0", START, END, False
    )

    second = execution_lock_key(
        "2.0.0", START, END, False
    )

    assert first != second


def test_equivalent_timezones():
    offset = timezone(timedelta(hours=1))

    first = execution_lock_key(
        PIPELINE_VERSION, START, END, False
    )

    second = execution_lock_key(
        PIPELINE_VERSION,
        START.astimezone(offset),
        END.astimezone(offset),
        False,
    )

    assert first == second


def test_lock_key_signed_bigint():
    key = execution_lock_key(
        PIPELINE_VERSION, START, END, False
    )

    assert -(2 ** 63) <= key < 2 ** 63


def test_invalid_synthetic_flag():
    with pytest.raises(ValueError):
        execution_lock_key(
            PIPELINE_VERSION, START, END, "false"
        )


def test_valid_counters():
    counters = {
        field: 0
        for field in COUNTER_FIELDS
    }

    counters["received_logs"] = 100

    assert validate_counters(counters) == counters


def test_negative_counter():
    counters = {
        field: 0
        for field in COUNTER_FIELDS
    }

    counters["received_logs"] = -1

    with pytest.raises(ValueError):
        validate_counters(counters)


def test_invalid_counter_type():
    counters = {
        field: 0
        for field in COUNTER_FIELDS
    }

    counters["received_logs"] = "100"

    with pytest.raises(ValueError):
        validate_counters(counters)


def test_missing_counter():
    with pytest.raises(KeyError):
        validate_counters({})
