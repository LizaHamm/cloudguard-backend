
from unittest.mock import MagicMock

from app.ml.collector import (
    collect_logs,
    insert_log,
)
from app.ml.parser import parse_log


TIMESTAMP = "2026-12-25T20:56:07.072099182Z"

NORMAL_LOG = (
    f'{TIMESTAMP} INFO: '
    '"GET /health HTTP/1.1" 200 OK'
)

ERROR_LOG = (
    f'{TIMESTAMP} ERROR: '
    '"POST /api/incidents HTTP/1.1" 503'
)


def mock_connection():
    connection = MagicMock()

    cursor = (
        connection.cursor.return_value
        .__enter__.return_value
    )

    return connection, cursor


def test_insert_new_log():
    connection, cursor = mock_connection()
    cursor.fetchone.return_value = (42,)

    log = parse_log(NORMAL_LOG, "BACKEND")

    assert insert_log(connection, log) == 42

    cursor.execute.assert_called_once()

    sql, parameters = cursor.execute.call_args.args

    assert "ON CONFLICT (fingerprint)" in sql
    assert parameters["source"] == "BACKEND"


def test_duplicate_log():
    connection, cursor = mock_connection()
    cursor.fetchone.return_value = None

    log = parse_log(NORMAL_LOG, "BACKEND")

    assert insert_log(connection, log) is None


def test_collect_valid_logs():
    connection, cursor = mock_connection()

    cursor.fetchone.side_effect = [(1,), (2,)]

    result = collect_logs(
        connection,
        [NORMAL_LOG, ERROR_LOG],
        "BACKEND",
        service_id=1,
        is_synthetic=True,
    )

    assert result.total == 2
    assert result.inserted == 2
    assert result.duplicates == 0
    assert result.rejected == 0


def test_collect_invalid_log():
    connection, cursor = mock_connection()

    result = collect_logs(
        connection,
        ["invalid log"],
        "BACKEND",
        is_synthetic=True,
    )

    assert result.total == 1
    assert result.rejected == 1
    assert result.inserted == 0

    cursor.execute.assert_not_called()


def test_collect_duplicate_logs():
    connection, cursor = mock_connection()

    cursor.fetchone.side_effect = [(1,), None]

    result = collect_logs(
        connection,
        [NORMAL_LOG, NORMAL_LOG],
        "BACKEND",
        is_synthetic=True,
    )

    assert result.total == 2
    assert result.inserted == 1
    assert result.duplicates == 1


def test_collect_mixed_logs():
    connection, cursor = mock_connection()

    cursor.fetchone.side_effect = [(1,), None, (2,)]

    result = collect_logs(
        connection,
        [
            NORMAL_LOG,
            "invalid log",
            NORMAL_LOG,
            ERROR_LOG,
        ],
        "BACKEND",
        is_synthetic=True,
    )

    assert result.total == 4
    assert result.inserted == 2
    assert result.duplicates == 1
    assert result.rejected == 1


def test_synthetic_flag_preserved():
    connection, cursor = mock_connection()
    cursor.fetchone.return_value = (1,)

    collect_logs(
        connection,
        [ERROR_LOG],
        "BACKEND",
        service_id=1,
        is_synthetic=True,
    )

    _, parameters = cursor.execute.call_args.args

    assert parameters["is_synthetic"] is True
    assert parameters["service_id"] == 1


def test_empty_collection():
    connection, cursor = mock_connection()

    result = collect_logs(
        connection,
        [],
        "BACKEND",
        is_synthetic=True,
    )

    assert result.total == 0
    assert result.inserted == 0
    assert result.duplicates == 0
    assert result.rejected == 0

    cursor.execute.assert_not_called()
