
import pytest

from app.ml.parser import parse_log


TIMESTAMP = "2026-12-25T20:56:07.072099182Z"


def test_backend_healthcheck():
    raw = (
        f'{TIMESTAMP} INFO: 10.42.0.1:40328 - '
        '"GET /health HTTP/1.1" 200 OK'
    )

    result = parse_log(raw, "BACKEND")

    assert result["severity"] == "INFO"
    assert result["http_status"] == 200
    assert result["is_healthcheck"] is True
    assert result["request_path"] == "/health"


def test_backend_server_error():
    raw = (
        f'{TIMESTAMP} ERROR: '
        '"POST /api/incidents HTTP/1.1" 503 '
        'response_time_ms=2500'
    )

    result = parse_log(raw, "BACKEND", service_id=1)

    assert result["severity"] == "ERROR"
    assert result["http_status"] == 503
    assert result["response_time_ms"] == 2500
    assert result["service_id"] == 1
    assert result["is_healthcheck"] is False


def test_nginx_kubernetes_probe():
    raw = (
        f'{TIMESTAMP} 10.42.0.1 - - '
        '[25/Dec/2026:20:57:43 +0000] '
        '"GET / HTTP/1.1" 200 3923 "-" '
        '"kube-probe/1.37" "-"'
    )

    result = parse_log(raw, "NGINX")

    assert result["severity"] == "INFO"
    assert result["http_status"] == 200
    assert result["is_healthcheck"] is True


def test_nginx_client_error():
    raw = (
        f'{TIMESTAMP} '
        '"GET /unknown HTTP/1.1" 404'
    )

    result = parse_log(raw, "NGINX")

    assert result["severity"] == "WARNING"


def test_postgresql_normal_log():
    raw = (
        f"{TIMESTAMP} "
        "2026-12-25 20:56:07 UTC [1] "
        "LOG: checkpoint complete"
    )

    result = parse_log(raw, "POSTGRESQL")

    assert result["severity"] == "INFO"
    assert result["http_status"] is None
    assert result["response_time_ms"] is None


def test_postgresql_fatal_error():
    raw = (
        f"{TIMESTAMP} "
        "FATAL: remaining connection slots are reserved"
    )

    result = parse_log(raw, "POSTGRESQL")

    assert result["severity"] == "CRITICAL"


def test_fingerprint_is_deterministic():
    raw = f"{TIMESTAMP} ERROR: database unavailable"

    first = parse_log(raw, "BACKEND")
    second = parse_log(raw, "BACKEND")

    assert first["fingerprint"] == second["fingerprint"]
    assert len(first["fingerprint"]) == 64


def test_different_sources_have_different_fingerprints():
    raw = f"{TIMESTAMP} ERROR: connection refused"

    first = parse_log(raw, "BACKEND")
    second = parse_log(raw, "POSTGRESQL")

    assert first["fingerprint"] != second["fingerprint"]


def test_synthetic_log():
    raw = f"{TIMESTAMP} ERROR: simulated failure"

    result = parse_log(
        raw,
        "BACKEND",
        is_synthetic=True,
    )

    assert result["is_synthetic"] is True


def test_timestamp_normalization():
    raw = f"{TIMESTAMP} INFO: application started"

    result = parse_log(raw, "BACKEND")

    assert result["logged_at"].microsecond == 72099
    assert result["logged_at"].utcoffset().total_seconds() == 0


@pytest.mark.parametrize(
    "raw,source",
    [
        ("", "BACKEND"),
        ("invalid log", "BACKEND"),
        (f"{TIMESTAMP} INFO: test", "UNKNOWN"),
        (f"{TIMESTAMP} ", "BACKEND"),
        (
            f'{TIMESTAMP} "GET / HTTP/1.1" 999',
            "NGINX",
        ),
    ],
)
def test_invalid_logs(raw, source):
    with pytest.raises(ValueError):
        parse_log(raw, source)


def test_failed_healthcheck_preserves_error():
    raw = (
        f'{TIMESTAMP} ERROR: '
        '"GET /health HTTP/1.1" 503'
    )

    result = parse_log(raw, "BACKEND")

    assert result["is_healthcheck"] is True
    assert result["severity"] == "ERROR"


def test_missing_latency_is_not_zero():
    raw = f"{TIMESTAMP} INFO: application started"

    result = parse_log(raw, "BACKEND")

    assert result["response_time_ms"] is None
