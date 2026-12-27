
"""Tests for automatic incident correlation."""

import pytest

from app.ml.correlation import (
    normalize_path,
    fault_signature,
    correlation_for_log,
)


def make_log(**changes):

    log = {
        "source": "BACKEND",
        "service_id": 1,
        "message": "Service unavailable",
        "http_status": 503,
        "request_path": "/api/orders/123",
        "response_time_ms": 3500,
    }

    log.update(changes)

    return log


@pytest.mark.parametrize(
    "path, expected",
    [
        ("/api/orders/123", "/api/orders/:id"),
        ("/api/orders/456", "/api/orders/:id"),
        ("/api/orders?limit=10", "/api/orders"),
        ("/API/Orders", "/api/orders"),
        ("/", "/"),
        (None, "unknown"),
        (
            "/users/550e8400-e29b-41d4-a716-446655440000",
            "/users/:id",
        ),
    ],
)
def test_normalize_path(path, expected):

    assert normalize_path(path) == expected


def test_same_fault_same_key():

    first = make_log(
        request_path="/api/orders/123"
    )

    second = make_log(
        request_path="/api/orders/456"
    )

    assert correlation_for_log(first) == (
        correlation_for_log(second)
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"service_id": 2},
        {"source": "NGINX"},
        {"http_status": 500},
        {"request_path": "/api/payments"},
    ],
)
def test_different_fault_different_key(changes):

    assert correlation_for_log(make_log()) != (
        correlation_for_log(make_log(**changes))
    )


@pytest.mark.parametrize(
    "message, expected",
    [
        (
            "ERROR: too many connections",
            "database_connection_saturation",
        ),
        (
            "ERROR: connection pool exhausted",
            "database_connection_saturation",
        ),
        (
            "FATAL: database unavailable",
            "database_unavailable",
        ),
        (
            "ERROR: connection refused",
            "database_unavailable",
        ),
        (
            "ERROR: deadlock detected",
            "database_deadlock",
        ),
        (
            "WARNING: statement timeout",
            "database_timeout",
        ),
    ],
)
def test_database_signatures(message, expected):

    log = make_log(
        source="POSTGRESQL",
        message=message,
        http_status=None,
    )

    assert fault_signature(log) == expected


def test_latency_signature():

    log = make_log(
        http_status=200,
        response_time_ms=3500,
    )

    assert fault_signature(log) == (
        "high_latency:/api/orders/:id"
    )


def test_extract_path_from_message():

    log = make_log(
        request_path=None,
        message=(
            'ERROR: "GET /api/orders/123 '
            'HTTP/1.1" 503'
        ),
    )

    assert fault_signature(log) == (
        "http_503:/api/orders/:id"
    )


def test_normal_log_has_no_signature():

    log = make_log(
        http_status=200,
        response_time_ms=30,
    )

    assert fault_signature(log) is None
    assert correlation_for_log(log) is None


def test_unknown_database_fault():

    log = make_log(
        source="POSTGRESQL",
        message="Unknown database event",
        http_status=None,
    )

    assert correlation_for_log(log) is None


def test_key_format():

    key = correlation_for_log(make_log())

    assert len(key) == 64
    assert all(c in "0123456789abcdef" for c in key)
