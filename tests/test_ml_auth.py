
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import hash_password, issue_token


# Identifiants fictifs reserves aux tests unitaires.
TEST_PASSWORD = "CloudGuard-Test-Password-Only"


@pytest.fixture
def client(monkeypatch):
    # Cle JWT fictive, restauree automatiquement apres le test.
    monkeypatch.setenv("JWT_SECRET", "test-secret-" + "x" * 64)

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def password_hash():
    return hash_password(TEST_PASSWORD)


@pytest.fixture
def mock_user(monkeypatch):
    """
    Simule uniquement la connexion PostgreSQL.
    La logique d'authentification reste reelle.
    """

    def configure(user):
        conn = MagicMock()
        conn.execute.return_value.fetchone.return_value = user

        @contextmanager
        def fake_connect():
            yield conn

        monkeypatch.setattr("app.main.connect", fake_connect)

        return conn

    return configure


def build_user(role, password_hash):
    return {
        "id": 4,
        "name": f"Test {role}",
        "email": "test@cloudguard.test",
        "role": role,
        "password_hash": password_hash,
    }


def test_service_account_cannot_login(
    client, mock_user, password_hash
):
    # Meme avec un mot de passe valide, SERVICE doit etre refuse.
    mock_user(build_user("SERVICE", password_hash))

    response = client.post(
        "/api/auth/login",
        json={
            "email": "test@cloudguard.test",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 401
    assert "access_token" not in response.json()


def test_service_account_cannot_access_protected_route(
    client, mock_user, password_hash
):
    user = build_user("SERVICE", password_hash)
    user.pop("password_hash")

    mock_user(user)

    # Simulation d'un JWT valide associe au compte technique.
    token = issue_token(user["id"])

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role",
    ["ADMIN", "TECHNICIAN", "SUPERVISOR"],
)
def test_human_account_can_login(
    client, mock_user, password_hash, role
):
    mock_user(build_user(role, password_hash))

    response = client.post(
        "/api/auth/login",
        json={
            "email": "test@cloudguard.test",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == role
    assert "password_hash" not in data["user"]


@pytest.mark.parametrize(
    "role",
    ["ADMIN", "TECHNICIAN", "SUPERVISOR"],
)
def test_human_account_can_access_protected_route(
    client, mock_user, password_hash, role
):
    user = build_user(role, password_hash)
    user.pop("password_hash")

    mock_user(user)

    token = issue_token(user["id"])

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["role"] == role
    assert "password_hash" not in response.json()


def test_unknown_account_cannot_login(client, mock_user):
    mock_user(None)

    response = client.post(
        "/api/auth/login",
        json={
            "email": "unknown@cloudguard.test",
            "password": TEST_PASSWORD,
        },
    )

    assert response.status_code == 401
    assert "access_token" not in response.json()


def test_unknown_account_cannot_access_protected_route(
    client, mock_user
):
    mock_user(None)

    token = issue_token(999999)

    response = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_human_account_wrong_password(
    client, mock_user, password_hash
):
    mock_user(build_user("ADMIN", password_hash))

    response = client.post(
        "/api/auth/login",
        json={
            "email": "test@cloudguard.test",
            "password": "Incorrect-Test-Password",
        },
    )

    assert response.status_code == 401
    assert "access_token" not in response.json()


def test_invalid_token_is_rejected(client):
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
