
"""Tests de protection des informations sensibles."""

from unittest.mock import MagicMock

from app.ml.collector import insert_log, sanitize_message
from app.ml.parser import parse_log


def make_log():
    return parse_log(
        '2026-12-27T09:00:00Z ERROR: '
        '192.168.1.25:12345 - '
        '"GET /api/users/123?token=secret123 HTTP/1.1" '
        '503 response_time_ms=3500 '
        'password=private456 email=user@example.com',
        "BACKEND",
        service_id=4,
        is_synthetic=False,
    )


def test_sensitive_values_removed():

    message = sanitize_message(make_log())

    for value in (
        "192.168.1.25",
        "/api/users",
        "secret123",
        "private456",
        "user@example.com",
    ):
        assert value not in message


def test_technical_information_preserved():

    message = sanitize_message(make_log())

    assert "severity=ERROR" in message
    assert "method=GET" in message
    assert "http_status=503" in message
    assert "response_time_ms=3500.00" in message


def test_original_log_not_modified():

    log = make_log()
    original = dict(log)

    sanitize_message(log)

    assert log == original


def test_database_receives_safe_message():

    log = make_log()

    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (42,)

    assert insert_log(connection, log) == 42

    parameters = cursor.execute.call_args.args[1]

    assert parameters["message"] == sanitize_message(log)
    assert parameters["fingerprint"] == log["fingerprint"]
    assert parameters["http_status"] == 503
    assert "secret123" not in parameters["message"]
    assert "secret123" in log["message"]


def test_postgresql_sensitive_sql_removed():

    log = parse_log(
        "2026-12-27T09:00:00Z ERROR: "
        "too many connections "
        "SELECT * FROM users WHERE password='secret'",
        "POSTGRESQL",
        service_id=6,
    )

    message = sanitize_message(log)

    assert "category=connection_saturation" in message
    assert "SELECT" not in message
    assert "secret" not in message


def test_healthcheck_preserved():

    log = parse_log(
        '2026-12-27T09:00:00Z INFO: '
        '127.0.0.1:12345 - '
        '"GET /health HTTP/1.1" 200 OK',
        "BACKEND",
        service_id=4,
    )

    message = sanitize_message(log)

    assert "healthcheck=true" in message
    assert "127.0.0.1" not in message


def test_unrecognized_message_not_exposed():

    message = sanitize_message({
        "message": "Authorization: Bearer private-token",
        "severity": "UNKNOWN",
    })

    assert "private-token" not in message
    assert message == "CloudGuard technical log | severity=UNKNOWN"
