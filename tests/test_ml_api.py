
"""Tests for authenticated ML reporting endpoints."""

from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

import app.main as main


ENDPOINTS = [
    "/api/ml/stats",
    "/api/ml/predictions",
    "/api/ml/incidents",
    "/api/ml/technicians",
]


@pytest.fixture
def client(monkeypatch):

    monkeypatch.setattr(main, "PHASE", 2)
    monkeypatch.setattr(main, "secret", lambda: "test-secret")

    main.app.dependency_overrides.clear()

    with TestClient(main.app) as test_client:
        yield test_client

    main.app.dependency_overrides.clear()


def authenticate(role):

    main.app.dependency_overrides[
        main.current_user
    ] = lambda: {
        "id": 2,
        "name": "Test user",
        "role": role,
    }


@pytest.fixture
def database(monkeypatch):

    connection = MagicMock()

    connection.execute.return_value.fetchall.return_value = []

    @contextmanager
    def fake_connect():
        yield connection

    monkeypatch.setattr(main, "connect", fake_connect)

    monkeypatch.setattr(
        main,
        "get_ml_dashboard",
        lambda conn: {
            "detection": {"total_predictions": 0},
            "incidents": {"total_ml_incidents": 0},
            "priorities": [],
            "logs": [],
        },
    )

    return connection


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_authentication_required(client, endpoint):

    response = client.get(endpoint)

    assert response.status_code == 401


@pytest.mark.parametrize("role", ["ADMIN", "SUPERVISOR"])
@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_authorized_roles(
    client, database, role, endpoint
):

    authenticate(role)

    response = client.get(endpoint)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "endpoint",
    [
        "/api/ml/stats",
        "/api/ml/predictions",
        "/api/ml/technicians",
    ],
)
def test_technician_restricted(
    client, database, endpoint
):

    authenticate("TECHNICIAN")

    response = client.get(endpoint)

    assert response.status_code == 403

    database.execute.assert_not_called()


def test_technician_incident_scope(client, database):

    authenticate("TECHNICIAN")

    response = client.get("/api/ml/incidents")

    assert response.status_code == 200

    sql, params = database.execute.call_args.args

    assert "i.created_by=%s OR i.assigned_to=%s" in sql
    assert "i.source = 'ML'" in sql
    assert params[:2] == [2, 2]


def test_prediction_filters(client, database):

    authenticate("ADMIN")

    response = client.get(
        "/api/ml/predictions",
        params={
            "anomalies_only": True,
            "priority": "HIGH",
            "service_id": 1,
            "is_synthetic": False,
            "limit": 10,
            "offset": 5,
        },
    )

    assert response.status_code == 200

    sql, params = database.execute.call_args.args

    assert "is_anomaly = TRUE" in sql
    assert "predicted_priority = %s" in sql
    assert "is_synthetic = %s" in sql
    assert "service_id = %s" in sql

    assert params == [
        "HIGH", False, 1, 10, 5
    ]


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=101",
        "offset=-1",
        "service_id=0",
        "priority=INVALID",
    ],
)
def test_invalid_parameters(client, database, query):

    authenticate("ADMIN")

    response = client.get(
        f"/api/ml/predictions?{query}"
    )

    assert response.status_code == 422


def test_service_technician_stats(client, database):

    authenticate("SUPERVISOR")

    response = client.get(
        "/api/ml/technicians?service_id=3"
    )

    assert response.status_code == 200

    sql, params = database.execute.call_args.args

    assert "v_technician_service_stats" in sql
    assert params == (3,)


def test_dashboard_structure(client, database):

    authenticate("ADMIN")

    response = client.get("/api/ml/stats")

    assert response.status_code == 200

    assert set(response.json()) == {
        "detection",
        "incidents",
        "priorities",
        "logs",
    }


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_phase_one_disabled(
    client, database, monkeypatch, endpoint
):

    authenticate("ADMIN")

    monkeypatch.setattr(main, "PHASE", 1)

    response = client.get(endpoint)

    assert response.status_code == 404
