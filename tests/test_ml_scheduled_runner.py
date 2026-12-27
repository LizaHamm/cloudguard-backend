
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, Mock, patch

import pytest

from app.ml.execution_repository import COUNTER_FIELDS
from app.ml.scheduled_runner import (
    execute_window,
    load_config,
    parse_window_end,
)


MODULE = "app.ml.scheduled_runner"

START = datetime(
    2026, 12, 27, 9, 0,
    tzinfo=timezone.utc,
)

END = START + timedelta(minutes=5)

TARGETS = [{
    "source": "BACKEND",
    "service_id": 1,
    "selector": "app=backend",
    "container": "backend",
    "service_name": "CloudGuard Backend",
}]


@pytest.fixture
def components():
    connection = MagicMock()
    connection.autocommit = False

    collector = Mock()

    collector.collect.return_value = {
        "records": [{
            "raw_log": "2026-12-27T09:01:00Z INFO test",
            "source": "BACKEND",
            "service_id": 1,
            "is_synthetic": False,
        }],
        "rejected_logs": 0,
    }

    worker = Mock()

    worker.process.return_value = {
        field: 0
        for field in COUNTER_FIELDS
    }

    worker.process.return_value.update({
        "received_logs": 1,
        "inserted_logs": 1,
        "analyzed_windows": 1,
        "normal_windows": 1,
        "inserted_predictions": 1,
    })

    return connection, collector, worker


@pytest.fixture
def repository():
    with (
        patch(f"{MODULE}.reserve_execution") as reserve,
        patch(f"{MODULE}.finish_success") as success,
        patch(f"{MODULE}.finish_failure") as failure,
    ):
        reserve.return_value = {
            "status": "RESERVED",
            "execution_id": 42,
        }

        yield reserve, success, failure


def run(components, **kwargs):
    connection, collector, worker = components

    return execute_window(
        connection,
        collector,
        worker,
        TARGETS,
        START,
        END,
        **kwargs,
    )


def test_success(components, repository):
    connection, collector, worker = components
    reserve, success, failure = repository

    report = run(components)

    assert report["status"] == "SUCCESS"
    assert report["database_committed"] is True

    connection.commit.assert_called_once()
    success.assert_called_once()
    failure.assert_not_called()


def test_automatic_tickets_disabled(
    components, repository
):
    connection, collector, worker = components

    report = run(components)

    assert report["automatic_ticket_creation"] is False

    worker.process.assert_called_once_with(
        connection,
        collector.collect.return_value["records"],
        create_tickets=False,
    )


def test_dry_run(components, repository):
    connection, _, _ = components

    report = run(components, dry_run=True)

    assert report["status"] == "SUCCESS"
    assert report["database_committed"] is False

    connection.rollback.assert_called_once()
    connection.commit.assert_not_called()


@pytest.mark.parametrize(
    "status",
    ["BUSY", "ALREADY_PROCESSED"],
)
def test_skip_execution(
    components, repository, status
):
    connection, collector, worker = components
    reserve, success, failure = repository

    reserve.return_value = {
        "status": status,
        "execution_id": None,
    }

    report = run(components)

    assert report["status"] == status

    collector.collect.assert_not_called()
    worker.process.assert_not_called()
    success.assert_not_called()
    failure.assert_not_called()

    connection.rollback.assert_called_once()


def test_collection_failure(
    components, repository
):
    connection, collector, worker = components
    _, success, failure = repository

    collector.collect.side_effect = (
        ConnectionError("Sensitive internal details")
    )

    report = run(components)

    assert report["status"] == "FAILED"
    assert report["error_type"] == "ConnectionError"

    worker.process.assert_not_called()
    success.assert_not_called()

    failure.assert_called_once_with(
        connection,
        42,
        "ML processing failed: ConnectionError",
    )

    connection.commit.assert_called_once()


def test_worker_failure(components, repository):
    connection, _, worker = components
    _, success, failure = repository

    worker.process.side_effect = RuntimeError(
        "Simulated inference failure"
    )

    report = run(components)

    assert report["status"] == "FAILED"

    success.assert_not_called()
    failure.assert_called_once()
    connection.commit.assert_called_once()


def test_failure_dry_run(
    components, repository
):
    connection, _, worker = components

    worker.process.side_effect = RuntimeError()

    report = run(components, dry_run=True)

    assert report["status"] == "FAILED"
    assert report["database_committed"] is False

    connection.rollback.assert_called_once()
    connection.commit.assert_not_called()


def test_rejected_logs_count(
    components, repository
):
    _, collector, _ = components

    collector.collect.return_value[
        "rejected_logs"
    ] = 2

    report = run(components)

    assert report["result"]["received_logs"] == 3
    assert report["result"]["rejected_logs"] == 2


def test_wrong_provenance(
    components, repository
):
    _, collector, worker = components

    collector.collect.return_value[
        "records"
    ][0]["is_synthetic"] = True

    report = run(components)

    assert report["status"] == "FAILED"
    worker.process.assert_not_called()


def test_empty_collection(
    components, repository
):
    _, collector, worker = components

    collector.collect.return_value["records"] = []

    worker.process.return_value = {
        field: 0
        for field in COUNTER_FIELDS
    }

    report = run(components)

    assert report["status"] == "SUCCESS"
    assert report["result"]["received_logs"] == 0


def test_autocommit_rejected(
    components, repository
):
    connection, _, _ = components
    connection.autocommit = True

    with pytest.raises(ValueError):
        run(components)


def test_reservation_failure(
    components, repository
):
    connection, _, _ = components
    reserve, _, _ = repository

    reserve.side_effect = RuntimeError()

    with pytest.raises(RuntimeError):
        run(components)

    connection.rollback.assert_called_once()


def test_commit_failure(
    components, repository
):
    connection, _, _ = components

    connection.commit.side_effect = RuntimeError()

    with pytest.raises(RuntimeError):
        run(components)

    connection.rollback.assert_called_once()


def write_config(tmp_path, config):
    path = tmp_path / "targets.json"

    path.write_text(
        json.dumps(config),
        encoding="utf-8",
    )

    return path


def test_valid_config(tmp_path):
    config = {
        "namespace": "cloudguard",
        "targets": TARGETS,
    }

    path = write_config(tmp_path, config)

    assert load_config(path) == config


def test_config_without_service_id(tmp_path):
    target = {
        key: value
        for key, value in TARGETS[0].items()
        if key != "service_id"
    }

    config = {
        "namespace": "cloudguard",
        "targets": [target],
    }

    path = write_config(tmp_path, config)

    assert load_config(path) == config


def test_empty_targets(tmp_path):
    path = write_config(tmp_path, {
        "namespace": "cloudguard",
        "targets": [],
    })

    with pytest.raises(ValueError):
        load_config(path)


def test_invalid_namespace(tmp_path):
    path = write_config(tmp_path, {
        "namespace": "",
        "targets": TARGETS,
    })

    with pytest.raises(ValueError):
        load_config(path)


def test_duplicate_targets(tmp_path):
    path = write_config(tmp_path, {
        "namespace": "cloudguard",
        "targets": TARGETS * 2,
    })

    with pytest.raises(ValueError):
        load_config(path)


def test_invalid_source(tmp_path):
    path = write_config(tmp_path, {
        "namespace": "cloudguard",
        "targets": [
            dict(TARGETS[0], source="UNKNOWN")
        ],
    })

    with pytest.raises(ValueError):
        load_config(path)


@pytest.mark.parametrize(
    "service_name",
    ["", "   ", None, 123],
)
def test_invalid_service(tmp_path, service_name):
    path = write_config(tmp_path, {
        "namespace": "cloudguard",
        "targets": [
            dict(
                TARGETS[0],
                service_name=service_name,
            )
        ],
    })

    with pytest.raises(ValueError):
        load_config(path)


def test_missing_service_name(tmp_path):
    target = {
        key: value
        for key, value in TARGETS[0].items()
        if key != "service_name"
    }

    path = write_config(tmp_path, {
        "namespace": "cloudguard",
        "targets": [target],
    })

    with pytest.raises(ValueError):
        load_config(path)


def test_empty_selector(tmp_path):
    path = write_config(tmp_path, {
        "namespace": "cloudguard",
        "targets": [
            dict(TARGETS[0], selector="")
        ],
    })

    with pytest.raises(ValueError):
        load_config(path)


def test_explicit_window():
    assert parse_window_end(
        "2026-12-27T09:05:00Z"
    ) == END


def test_explicit_window_timezone():
    with pytest.raises(ValueError):
        parse_window_end(
            "2026-12-27T09:05:00"
        )


# PR16 trusted configuration fixture
import pytest as _pr16_pytest

@_pr16_pytest.fixture(autouse=True)
def _pr16_config_root(tmp_path, monkeypatch):
    from app.ml import scheduled_runner
    monkeypatch.setattr(scheduled_runner, "CONFIG_ROOT", tmp_path)
