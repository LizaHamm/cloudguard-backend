
import os
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from app.ml.collector import collect_logs
from app.ml.parser import parse_log


def test_collect_logs_postgresql():

    dsn = os.getenv("ML_COLLECTOR_TEST_DATABASE_URL")

    if not dsn:
        pytest.skip("Connexion PostgreSQL non configuree")

    config = conninfo_to_dict(dsn)

    assert config["host"] == "127.0.0.1"
    assert config["port"] == "15433"
    assert config["dbname"] == "cloudguard"
    assert config["user"] == "cloudguard_ml"

    marker = uuid4().hex

    normal_log = (
        "2026-12-25T20:56:07.072099182Z "
        'INFO: "GET /health HTTP/1.1" 200 OK '
        f"test_id={marker}"
    )

    error_log = (
        "2026-12-25T20:56:08.072099182Z "
        'ERROR: "POST /api/incidents HTTP/1.1" 503 '
        f"response_time_ms=2500 test_id={marker}"
    )

    with psycopg.connect(dsn) as connection:

        try:
            user = connection.execute(
                "SELECT current_user"
            ).fetchone()[0]

            assert user == "cloudguard_ml"

            print(f"\nUtilisateur PostgreSQL : {user}")

            result = collect_logs(
                connection,
                [
                    normal_log,
                    error_log,
                    normal_log,
                    "invalid log",
                ],
                "BACKEND",
                service_id=1,
                is_synthetic=True,
            )

            assert result.total == 4
            assert result.inserted == 2
            assert result.duplicates == 1
            assert result.rejected == 1

            print(f"Premiere collecte : {result}")

            fingerprint = parse_log(
                error_log,
                "BACKEND",
            )["fingerprint"]

            row = connection.execute(
                """
                SELECT
                    source,
                    severity,
                    http_status,
                    response_time_ms,
                    service_id,
                    is_synthetic
                FROM public.system_log
                WHERE fingerprint = %s
                """,
                (fingerprint,),
            ).fetchone()

            assert row == (
                "BACKEND",
                "ERROR",
                503,
                2500.0,
                1,
                True,
            )

            print(f"Log enregistre : {row}")

            second_result = collect_logs(
                connection,
                [normal_log, error_log],
                "BACKEND",
                service_id=1,
                is_synthetic=True,
            )

            assert second_result.total == 2
            assert second_result.inserted == 0
            assert second_result.duplicates == 2
            assert second_result.rejected == 0

            print(f"Deuxieme collecte : {second_result}")

            count = connection.execute(
                """
                SELECT COUNT(*)
                FROM public.system_log
                WHERE message LIKE %s
                """,
                (f"%{marker}%",),
            ).fetchone()[0]

            assert count == 2

            print(f"Nombre de logs uniques : {count}")

        finally:
            connection.rollback()
            print("Transaction annulee : ROLLBACK")

        remaining = connection.execute(
            """
            SELECT COUNT(*)
            FROM public.system_log
            WHERE message LIKE %s
            """,
            (f"%{marker}%",),
        ).fetchone()[0]

        assert remaining == 0

        print(f"Logs de test restants : {remaining}")
