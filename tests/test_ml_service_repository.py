
from unittest.mock import MagicMock

import pytest

from app.ml.service_repository import resolve_targets


TARGET = {
    "source": "BACKEND",
    "selector": "app=cloudguard-backend",
    "container": "backend",
    "service_name": "CloudGuard Backend",
}


@pytest.fixture
def database():
    connection = MagicMock()

    cursor = (
        connection.cursor.return_value
        .__enter__.return_value
    )

    cursor.fetchone.return_value = {
        "id": 4,
    }

    return connection, cursor


def test_resolve_single_target(database):
    connection, cursor = database

    result = resolve_targets(
        connection,
        [TARGET],
    )

    assert result == [{
        "source": "BACKEND",
        "selector": "app=cloudguard-backend",
        "container": "backend",
        "service_id": 4,
    }]

    cursor.execute.assert_called_once()

    assert cursor.execute.call_args.args[1] == (
        "CloudGuard Backend",
    )


def test_resolve_multiple_targets(database):
    connection, cursor = database

    cursor.fetchone.side_effect = [
        {"id": 4},
        {"id": 5},
        {"id": 6},
    ]

    targets = [
        TARGET,
        {
            "source": "NGINX",
            "selector": "app=cloudguard-frontend",
            "container": "frontend",
            "service_name": "CloudGuard Frontend",
        },
        {
            "source": "POSTGRESQL",
            "selector": "app=postgres",
            "container": "postgres",
            "service_name": "CloudGuard PostgreSQL",
        },
    ]

    result = resolve_targets(
        connection,
        targets,
    )

    assert len(result) == 3

    assert [
        target["service_id"]
        for target in result
    ] == [4, 5, 6]

    assert cursor.execute.call_count == 3


@pytest.mark.parametrize(
    "service_name",
    ["", "   ", None, 123],
)
def test_invalid_service_name(
    database,
    service_name,
):
    connection, cursor = database

    target = dict(
        TARGET,
        service_name=service_name,
    )

    with pytest.raises(
        ValueError,
        match="Invalid service name",
    ):
        resolve_targets(
            connection,
            [target],
        )

    cursor.execute.assert_not_called()


def test_missing_service_name(database):
    connection, cursor = database

    target = {
        key: value
        for key, value in TARGET.items()
        if key != "service_name"
    }

    with pytest.raises(ValueError):
        resolve_targets(
            connection,
            [target],
        )

    cursor.execute.assert_not_called()


def test_unknown_service(database):
    connection, cursor = database

    cursor.fetchone.return_value = None

    with pytest.raises(
        ValueError,
        match="Technical service not found",
    ):
        resolve_targets(
            connection,
            [TARGET],
        )


def test_empty_targets(database):
    connection, cursor = database

    assert resolve_targets(
        connection,
        [],
    ) == []

    cursor.execute.assert_not_called()


def test_dynamic_service_id(database):
    connection, cursor = database

    cursor.fetchone.return_value = {
        "id": 125,
    }

    result = resolve_targets(
        connection,
        [TARGET],
    )

    assert result[0]["service_id"] == 125


def test_database_error_propagates(database):
    connection, cursor = database

    cursor.execute.side_effect = RuntimeError(
        "Database unavailable"
    )

    with pytest.raises(RuntimeError):
        resolve_targets(
            connection,
            [TARGET],
        )
