"""CLI and transaction tests: PostgreSQL and Kubernetes are mocked."""
import json
import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, Mock

import pytest

from app.ml import runner, scheduled_runner as scheduled
from app.ml.worker import WorkerResult


@pytest.mark.parametrize("value,expected", [("True", True), (" 1 ", True), ("FALSE", False), ("0", False)])
def test_boolean(value, expected):
    assert runner.parse_boolean(value) is expected


def test_invalid_boolean():
    with pytest.raises(ValueError):
        runner.parse_boolean("yes")


@pytest.mark.parametrize("contents,error", [
    ("raw_log\nabc\n", "Missing CSV"),
    ("raw_log,source,service_id,is_synthetic\n", "No logs"),
    ("raw_log,source,service_id,is_synthetic\nfoo,BACKEND,1,no\n", "Invalid boolean"),
])
def test_invalid_csv(tmp_path, contents, error):
    path = tmp_path / "logs.csv"
    path.write_text(contents)
    with pytest.raises(ValueError, match=error):
        runner.load_records(path, root=tmp_path)


def test_runner_missing_database(monkeypatch):
    monkeypatch.delenv("ML_DATABASE_URL", raising=False)
    monkeypatch.setattr(sys, "argv", ["runner", "--input", "data/ml/logs.csv"])
    with pytest.raises(SystemExit) as exc:
        runner.main()
    assert exc.value.code == 2


@pytest.fixture
def cli(monkeypatch):
    monkeypatch.setenv("ML_DATABASE_URL", "postgresql://test.invalid/db")
    connection = MagicMock()
    connect = Mock()
    connect.return_value.__enter__ = Mock(return_value=connection)
    connect.return_value.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(runner.psycopg, "connect", connect)
    return connection


@pytest.mark.parametrize("dry,dataclass", [(False, False), (True, True)])
def test_batch_cli(monkeypatch, cli, capsys, dry, dataclass):
    records = [{"raw_log": "test"}]
    monkeypatch.setattr(runner, "load_records", Mock(return_value=records))
    worker = Mock()
    worker.process.return_value = WorkerResult() if dataclass else {"received_logs": 0}
    monkeypatch.setattr(runner, "MLWorker", Mock(return_value=worker))
    argv = ["runner", "--input", "data/ml/logs.csv"]
    if dry:
        argv.append("--dry-run")
    monkeypatch.setattr(sys, "argv", argv)
    runner.main()
    report = json.loads(capsys.readouterr().out)
    assert report["database_committed"] is not dry
    assert report["automatic_ticket_creation"] is False
    worker.process.assert_called_once_with(cli, records, create_tickets=False)
    assert cli.commit.call_count == int(not dry)
    assert cli.rollback.call_count == int(dry)


def test_batch_error(monkeypatch, cli):
    monkeypatch.setattr(runner, "load_records", Mock(return_value=[]))
    worker = Mock()
    worker.process.side_effect = RuntimeError("test")
    monkeypatch.setattr(runner, "MLWorker", Mock(return_value=worker))
    monkeypatch.setattr(sys, "argv", ["runner", "--input", "data/ml/logs.csv"])
    with pytest.raises(RuntimeError):
        runner.main()
    cli.rollback.assert_called_once()
    cli.commit.assert_not_called()


@pytest.fixture
def scheduled_cli(monkeypatch, cli):
    start = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)
    end = start + timedelta(minutes=5)
    targets = [{"source": "BACKEND", "service_name": "CloudGuard Backend",
                "selector": "app=backend", "container": "backend"}]
    collector, worker = Mock(), Mock()
    monkeypatch.setattr(scheduled, "latest_completed_window", Mock(return_value=(start, end)))
    monkeypatch.setattr(scheduled, "load_config", Mock(return_value={
        "namespace": "cloudguard", "targets": targets}))
    monkeypatch.setattr(scheduled, "KubernetesCollector", Mock(return_value=collector))
    monkeypatch.setattr(scheduled, "MLWorker", Mock(return_value=worker))
    monkeypatch.setattr(scheduled, "resolve_targets", Mock(return_value=targets))
    execute = Mock(return_value={"status": "SUCCESS"})
    monkeypatch.setattr(scheduled, "execute_window", execute)
    return start, end, targets, collector, worker, execute


@pytest.mark.parametrize("explicit,status,code", [(False, "SUCCESS", 0), (True, "FAILED", 1)])
def test_scheduled_cli(monkeypatch, cli, scheduled_cli, capsys, explicit, status, code):
    start, end, targets, collector, worker, execute = scheduled_cli
    execute.return_value = {"status": status}
    argv = ["scheduled_runner", "--dry-run"]
    if explicit:
        argv += ["--window-end", end.isoformat()]
    monkeypatch.setattr(sys, "argv", argv)
    assert scheduled.main() == code
    assert json.loads(capsys.readouterr().out)["status"] == status
    cli.rollback.assert_called_once()
    execute.assert_called_once_with(cli, collector, worker, targets, start, end, dry_run=True)


@pytest.mark.parametrize("arguments", [
    ["--delay-seconds", "-1"],
    ["--window-end", "2026-12-27T09:10:00Z"],
])
def test_scheduled_cli_validation(monkeypatch, scheduled_cli, arguments):
    monkeypatch.setattr(sys, "argv", ["scheduled_runner", *arguments])
    with pytest.raises(SystemExit) as exc:
        scheduled.main()
    assert exc.value.code == 2


def test_scheduled_missing_db(monkeypatch):
    monkeypatch.delenv("ML_DATABASE_URL", raising=False)
    monkeypatch.setattr(sys, "argv", ["scheduled_runner"])
    with pytest.raises(SystemExit) as exc:
        scheduled.main()
    assert exc.value.code == 2
