"""Worker behaviour with mocked persistence and deterministic inference."""
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.ml import worker as mod


def record(service=1, synthetic=False, message="ERROR: fault"):
    return {"raw_log": f"2026-12-27T09:01:00Z {message}", "source": "BACKEND",
            "service_id": service, "is_synthetic": synthetic}


@pytest.fixture
def worker(monkeypatch):
    pipeline = Mock()
    pipeline.automatic_ticket_creation_enabled = False
    monkeypatch.setattr(mod, "InferencePipeline", Mock(return_value=pipeline))
    monkeypatch.setattr(mod, "store_log", Mock(return_value=(12, True)))
    monkeypatch.setattr(mod, "persist_prediction", Mock(return_value=(23, True)))
    monkeypatch.setattr(mod, "correlation_for_log", Mock(return_value="test-key"))
    monkeypatch.setattr(mod, "recommend_for_service",
                        Mock(return_value=SimpleNamespace(technician_id=7)))
    monkeypatch.setattr(mod, "create_incident_from_prediction", Mock())
    return mod.MLWorker(), pipeline


def set_prediction(pipeline, decision, action):
    def predict(features):
        return features.assign(
            decision=decision, action=action, anomaly_score=.9 if decision != "NORMAL" else .1,
            predicted_priority="HIGH" if decision != "NORMAL" else "NORMAL",
            confidence=.95 if decision != "NORMAL" else float("nan"))
    pipeline.predict.side_effect = predict


@pytest.mark.parametrize("bad", [
    {}, record(service=True), record(service=0), record(service="1"),
    record(synthetic="false"), {"service_id": 1, "is_synthetic": False,
                                "raw_log": "invalid", "source": "BACKEND"},
])
def test_bad_records(worker, bad):
    instance, pipeline = worker
    result = instance.process(Mock(), [bad])
    assert result["received_logs"] == result["rejected_logs"] == 1
    assert result["analyzed_windows"] == 0
    pipeline.predict.assert_not_called()


def test_empty_batch(worker):
    instance, pipeline = worker
    assert instance.process(Mock(), [])["received_logs"] == 0
    pipeline.predict.assert_not_called()


@pytest.mark.parametrize("decision,action,counter", [
    ("NORMAL", "NO_ACTION", "normal_windows"),
    ("SUSPECT", "MANUAL_REVIEW", "suspect_windows"),
    ("ANOMALY", "TICKET_CANDIDATE", "anomaly_windows"),
])
def test_batch_actions(worker, decision, action, counter):
    instance, pipeline = worker
    set_prediction(pipeline, decision, action)
    result = instance.process(Mock(), [record()])
    assert result[counter] == 1
    assert result["inserted_logs"] == result["inserted_predictions"] == 1
    assert result["linked_incidents"] == 0
    if decision == "ANOMALY":
        assert result["ticket_candidates"] == result["blocked_tickets"] == 1
        assert mod.persist_prediction.call_args.kwargs["recommended_technician_id"] == 7
    elif decision == "SUSPECT":
        assert result["manual_reviews"] == 1
    else:
        assert mod.persist_prediction.call_args.kwargs["predicted_priority"] is None
        assert mod.persist_prediction.call_args.kwargs["confidence"] is None
    mod.create_incident_from_prediction.assert_not_called()


@pytest.mark.parametrize("create,enabled,synthetic,inserted,allowed", [
    (True, True, False, True, True),
    (False, True, False, True, False),
    (True, False, False, True, False),
    (True, True, True, True, False),
    (True, True, False, False, False),
])
def test_ticket_safety(worker, create, enabled, synthetic, inserted, allowed):
    instance, pipeline = worker
    pipeline.automatic_ticket_creation_enabled = enabled
    set_prediction(pipeline, "ANOMALY", "TICKET_CANDIDATE")
    mod.persist_prediction.return_value = (23, inserted)
    result = instance.process(Mock(), [record(synthetic=synthetic)], create_tickets=create)
    assert result["linked_incidents"] == int(allowed)
    assert result["blocked_tickets"] == int(not allowed)
    assert result["duplicate_predictions"] == int(not inserted)
    assert mod.create_incident_from_prediction.call_count == int(allowed)
    if allowed:
        assert mod.create_incident_from_prediction.call_args.kwargs["enabled"] is True


def test_uncorrelated_and_no_recommendation(worker):
    instance, pipeline = worker
    set_prediction(pipeline, "ANOMALY", "TICKET_CANDIDATE")
    mod.correlation_for_log.return_value = None
    result = instance.process(Mock(), [record()])
    assert result["manual_reviews"] == 1
    mod.recommend_for_service.assert_not_called()
    mod.create_incident_from_prediction.assert_not_called()
    mod.correlation_for_log.return_value = "test-key"
    mod.recommend_for_service.return_value = None
    result = instance.process(Mock(), [record()])
    assert result["blocked_tickets"] == 1
    assert mod.persist_prediction.call_args.kwargs["recommended_technician_id"] is None


def test_duplicate_logs(worker):
    instance, pipeline = worker
    set_prediction(pipeline, "NORMAL", "NO_ACTION")
    mod.store_log.side_effect = [(12, True), (12, False)]
    result = instance.process(Mock(), [record(), record()])
    assert result["duplicate_logs"] == 1
    assert result["analyzed_windows"] == 1


@pytest.mark.parametrize("row,expected,error", [
    ((9, 1, False), (9, False), None),
    (None, None, RuntimeError),
    ((9, 2, False), None, ValueError),
    ((9, 1, True), None, ValueError),
])
def test_store_existing(monkeypatch, row, expected, error):
    monkeypatch.setattr(mod, "insert_log", Mock(return_value=None))
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = row
    log = {"fingerprint": "test", "service_id": 1, "is_synthetic": False}
    if error:
        with pytest.raises(error):
            mod.store_log(connection, log)
    else:
        assert mod.store_log(connection, log) == expected


def test_store_new(monkeypatch):
    monkeypatch.setattr(mod, "insert_log", Mock(return_value=12))
    conn = Mock()
    assert mod.store_log(conn, {}) == (12, True)
    conn.execute.assert_not_called()


def test_representative_ranking(monkeypatch):
    monkeypatch.setattr(mod, "correlation_for_log",
                        lambda log: log.get("correlation"))
    stamp = datetime(2026, 12, 27, tzinfo=timezone.utc)
    logs = [
        {"severity": "CRITICAL", "logged_at": stamp, "fingerprint": "a"},
        {"severity": "WARNING", "logged_at": stamp, "fingerprint": "b", "correlation": "x"},
        {"severity": "ERROR", "logged_at": stamp, "fingerprint": "c", "correlation": "x"},
    ]
    representative, correlation = mod.select_representative(logs)
    assert representative is logs[2]
    assert correlation == "x"
