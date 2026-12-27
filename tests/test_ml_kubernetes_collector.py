
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from app.ml.kubernetes_collector import (
    KubernetesCollector,
    parse_timestamp,
)


START = datetime(
    2026, 12, 27, 9, 0, tzinfo=timezone.utc
)

END = datetime(
    2026, 12, 27, 9, 5, tzinfo=timezone.utc
)

TARGET = {
    "source": "BACKEND",
    "service_id": 1,
    "selector": "app=backend",
    "container": "backend",
}


@pytest.fixture
def collector():
    instance = KubernetesCollector.__new__(
        KubernetesCollector
    )

    instance.namespace = "cloudguard"
    instance.list_pods = Mock(
        return_value=["backend-test"]
    )
    instance.read_logs = Mock(return_value=[])

    return instance


def test_timestamp():
    value = parse_timestamp(
        "2026-12-27T09:00:00.123456789Z INFO test"
    )

    assert value.tzinfo == timezone.utc
    assert value.microsecond == 123456


def test_invalid_timestamp():
    with pytest.raises(ValueError):
        parse_timestamp("invalid log")


def test_complete_window(collector):
    collector.read_logs.return_value = [
        "2026-12-27T08:59:59Z INFO before",
        "2026-12-27T09:00:00Z INFO start",
        "2026-12-27T09:03:00Z ERROR failure",
        "2026-12-27T09:05:00Z INFO next window",
    ]

    result = collector.collect(
        [TARGET], START, END
    )

    assert len(result["records"]) == 2
    assert result["rejected_logs"] == 0


def test_record_metadata(collector):
    collector.read_logs.return_value = [
        "2026-12-27T09:01:00Z ERROR failure"
    ]

    result = collector.collect(
        [TARGET], START, END
    )

    record = result["records"][0]

    assert record["source"] == "BACKEND"
    assert record["service_id"] == 1
    assert record["is_synthetic"] is False


def test_invalid_log_rejected(collector):
    collector.read_logs.return_value = [
        "invalid log"
    ]

    result = collector.collect(
        [TARGET], START, END
    )

    assert result["records"] == []
    assert result["rejected_logs"] == 1


def test_empty_logs(collector):
    result = collector.collect(
        [TARGET], START, END
    )

    assert result["records"] == []


def test_invalid_window(collector):
    with pytest.raises(ValueError):
        collector.collect([TARGET], END, START)


def test_invalid_source(collector):
    target = dict(TARGET, source="UNKNOWN")

    with pytest.raises(ValueError):
        collector.collect([target], START, END)


def test_invalid_service(collector):
    target = dict(TARGET, service_id=0)

    with pytest.raises(ValueError):
        collector.collect([target], START, END)


def test_no_running_pods(collector):
    collector.list_pods.return_value = []

    with pytest.raises(RuntimeError):
        collector.collect([TARGET], START, END)


def test_multiple_pods(collector):
    collector.list_pods.return_value = [
        "backend-1",
        "backend-2",
    ]

    collector.read_logs.return_value = [
        "2026-12-27T09:02:00Z INFO test"
    ]

    result = collector.collect(
        [TARGET], START, END
    )

    assert len(result["records"]) == 2
    assert collector.read_logs.call_count == 2


def test_api_failure(collector):
    collector.read_logs.side_effect = (
        ConnectionError("API unavailable")
    )

    with pytest.raises(ConnectionError):
        collector.collect([TARGET], START, END)
