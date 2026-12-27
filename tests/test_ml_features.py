
import numpy as np
import pandas as pd
import pytest

from app.ml.features import (
    FEATURE_COLUMNS,
    aggregate_window,
    build_features,
    safe_ratio,
)


def make_log(**kwargs):

    log = {
        "logged_at": "2026-12-01T10:01:00Z",
        "service_id": 1,
        "source": "BACKEND",
        "severity": "INFO",
        "http_status": 200,
        "response_time_ms": 100.0,
        "is_healthcheck": False,
        "is_synthetic": True,
        "is_anomaly": False,
        "episode_id": "episode-normal",
    }

    log.update(kwargs)

    return log


def test_safe_ratio():
    assert safe_ratio(2, 4) == 0.5
    assert safe_ratio(0, 0) == 0.0


def test_normal_window():

    logs = pd.DataFrame([
        make_log(response_time_ms=100),
        make_log(response_time_ms=200),
    ])

    result = aggregate_window(logs)

    assert result["log_count"] == 2
    assert result["error_count"] == 0
    assert result["error_rate"] == 0
    assert result["latency_mean"] == 150
    assert result["latency_max"] == 200
    assert result["latency_p95"] == pytest.approx(195)


def test_error_window():

    logs = pd.DataFrame([
        make_log(),
        make_log(
            severity="ERROR",
            http_status=503,
        ),
        make_log(
            severity="CRITICAL",
            http_status=500,
        ),
    ])

    result = aggregate_window(logs)

    assert result["error_count"] == 2
    assert result["error_rate"] == pytest.approx(2 / 3)
    assert result["critical_count"] == 1
    assert result["http_5xx_rate"] == pytest.approx(2 / 3)


def test_http_client_error():

    logs = pd.DataFrame([
        make_log(),
        make_log(
            severity="WARNING",
            http_status=404,
        ),
    ])

    result = aggregate_window(logs)

    assert result["warning_rate"] == 0.5
    assert result["http_4xx_rate"] == 0.5
    assert result["error_count"] == 0


def test_missing_latency():

    logs = pd.DataFrame([
        make_log(
            source="POSTGRESQL",
            http_status=None,
            response_time_ms=None,
        ),
    ])

    result = aggregate_window(logs)

    assert result["latency_mean"] == 0
    assert result["latency_max"] == 0
    assert result["latency_p95"] == 0
    assert result["latency_available_rate"] == 0


def test_partial_latency_availability():

    logs = pd.DataFrame([
        make_log(response_time_ms=200),
        make_log(
            source="POSTGRESQL",
            response_time_ms=None,
            http_status=None,
        ),
    ])

    result = aggregate_window(logs)

    assert result["latency_mean"] == 200
    assert result["latency_available_rate"] == 0.5


def test_healthcheck_failure():

    logs = pd.DataFrame([
        make_log(is_healthcheck=True),
        make_log(
            is_healthcheck=True,
            severity="ERROR",
            http_status=503,
        ),
        make_log(),
    ])

    result = aggregate_window(logs)

    assert result["healthcheck_count"] == 2
    assert result["healthcheck_failure_rate"] == 0.5


def test_postgresql_error_rate():

    logs = pd.DataFrame([
        make_log(
            source="POSTGRESQL",
            severity="ERROR",
            http_status=None,
        ),
        make_log(
            source="POSTGRESQL",
            http_status=None,
        ),
        make_log(),
    ])

    result = aggregate_window(logs)

    assert result["postgresql_error_rate"] == 0.5


def test_window_boundaries():

    logs = pd.DataFrame([
        make_log(logged_at="2026-12-01T10:04:59Z"),
        make_log(logged_at="2026-12-01T10:05:00Z"),
    ])

    result = build_features(logs)

    assert len(result) == 2
    assert result["log_count"].sum() == 2

    assert result.iloc[0]["window_start"].minute == 0
    assert result.iloc[1]["window_start"].minute == 5


def test_service_separation():

    logs = pd.DataFrame([
        make_log(service_id=1),
        make_log(service_id=2),
    ])

    result = build_features(logs)

    assert len(result) == 2
    assert set(result["service_id"]) == {1, 2}


def test_synthetic_separation():

    logs = pd.DataFrame([
        make_log(is_synthetic=True),
        make_log(is_synthetic=False),
    ])

    result = build_features(logs)

    assert len(result) == 2
    assert set(result["is_synthetic"]) == {True, False}


def test_window_labels():

    logs = pd.DataFrame([
        make_log(),
        make_log(
            is_anomaly=True,
            episode_id="failure-1",
        ),
        make_log(
            is_anomaly=True,
            episode_id="failure-2",
        ),
    ])

    result = build_features(
        logs,
        include_labels=True,
    )

    assert len(result) == 1
    assert bool(result.iloc[0]["is_anomaly"])
    assert (
        result.iloc[0]["anomaly_episode_ids"]
        == "failure-1|failure-2"
    )


def test_labels_excluded_from_model_features():

    logs = pd.DataFrame([make_log()])

    result = build_features(
        logs,
        include_labels=True,
    )

    assert len(FEATURE_COLUMNS) == 14

    assert "is_anomaly" not in FEATURE_COLUMNS
    assert "episode_id" not in FEATURE_COLUMNS
    assert "anomaly_episode_ids" not in FEATURE_COLUMNS
    assert "is_synthetic" not in FEATURE_COLUMNS

    assert np.isfinite(
        result[FEATURE_COLUMNS].to_numpy(dtype=float)
    ).all()


def test_empty_dataset():

    with pytest.raises(ValueError):
        build_features(pd.DataFrame())


def test_missing_service():

    logs = pd.DataFrame([
        make_log(service_id=None),
    ])

    with pytest.raises(ValueError):
        build_features(logs)


def test_missing_timestamp():

    logs = pd.DataFrame([
        make_log(logged_at=None),
    ])

    with pytest.raises(ValueError):
        build_features(logs)


def test_invalid_boolean():

    logs = pd.DataFrame([
        make_log(is_healthcheck="False"),
    ])

    with pytest.raises(ValueError):
        build_features(logs)
