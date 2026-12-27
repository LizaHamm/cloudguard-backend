
import getpass
import uuid
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row

from app.ml.execution_repository import (
    COUNTER_FIELDS,
    reserve_execution,
    finish_success,
    finish_failure,
)


def main():
    password = getpass.getpass(
        "Local cloudguard_ml password: "
    )

    config = {
        "host": "127.0.0.1",
        "port": 15433,
        "dbname": "cloudguard",
        "user": "cloudguard_ml",
        "password": password,
        "connect_timeout": 5,
    }

    start = datetime(
        2026, 12, 27, 9, 0,
        tzinfo=timezone.utc,
    )

    end = start + timedelta(minutes=5)

    version = f"integration-test-{uuid.uuid4().hex}"

    counters = {
        field: 0
        for field in COUNTER_FIELDS
    }

    counters.update({
        "received_logs": 100,
        "inserted_logs": 100,
        "analyzed_windows": 3,
        "normal_windows": 2,
        "anomaly_windows": 1,
        "inserted_predictions": 3,
        "ticket_candidates": 1,
        "blocked_tickets": 1,
    })

    with (
        psycopg.connect(**config) as first,
        psycopg.connect(**config) as second,
    ):
        try:
            print("\n=== TEST 1: Reserve execution ===")

            reservation = reserve_execution(
                first,
                start,
                end,
                is_synthetic=True,
                pipeline_version=version,
            )

            assert reservation["status"] == "RESERVED"

            execution_id = reservation["execution_id"]

            print("Execution reserved:", execution_id)
            print("PASS")

            print("\n=== TEST 2: Concurrent execution ===")

            concurrent = reserve_execution(
                second,
                start,
                end,
                is_synthetic=True,
                pipeline_version=version,
            )

            assert concurrent["status"] == "BUSY"

            second.rollback()

            print("Second worker blocked correctly")
            print("PASS")

            print("\n=== TEST 3: Failure with savepoint ===")

            try:
                with first.transaction():
                    raise RuntimeError(
                        "Simulated ML processing failure"
                    )
            except RuntimeError:
                finish_failure(
                    first,
                    execution_id,
                    "Simulated processing failure",
                )

            with first.cursor(
                row_factory=dict_row
            ) as cursor:
                cursor.execute(
                    """
                    SELECT status, attempt_count,
                           error_message, finished_at
                    FROM public.ml_execution
                    WHERE id = %s
                    """,
                    (execution_id,),
                )

                row = cursor.fetchone()

                assert row["status"] == "FAILED"
                assert row["attempt_count"] == 1
                assert row["error_message"] is not None
                assert row["finished_at"] is not None

            print("Failure recorded:", row)
            print("PASS")

            print("\n=== TEST 4: Retry failed execution ===")

            retry = reserve_execution(
                first,
                start,
                end,
                is_synthetic=True,
                pipeline_version=version,
            )

            assert retry["status"] == "RESERVED"
            assert retry["execution_id"] == execution_id

            with first.cursor(
                row_factory=dict_row
            ) as cursor:
                cursor.execute(
                    """
                    SELECT status, attempt_count,
                           error_message, finished_at
                    FROM public.ml_execution
                    WHERE id = %s
                    """,
                    (execution_id,),
                )

                row = cursor.fetchone()

                assert row["status"] == "RUNNING"
                assert row["attempt_count"] == 2
                assert row["error_message"] is None
                assert row["finished_at"] is None

            print("Execution recovered:", row)
            print("PASS")

            print("\n=== TEST 5: Successful execution ===")

            finish_success(
                first,
                execution_id,
                counters,
            )

            with first.cursor(
                row_factory=dict_row
            ) as cursor:
                cursor.execute(
                    """
                    SELECT *
                    FROM public.ml_execution
                    WHERE id = %s
                    """,
                    (execution_id,),
                )

                row = cursor.fetchone()

                assert row["status"] == "SUCCESS"
                assert row["attempt_count"] == 2
                assert row["finished_at"] is not None

                for field, value in counters.items():
                    assert row[field] == value

            print("Status:", row["status"])
            print("Attempts:", row["attempt_count"])
            print("Received logs:", row["received_logs"])
            print("Anomalies:", row["anomaly_windows"])
            print("PASS")

            print("\n=== TEST 6: Prevent duplicate processing ===")

            duplicate = reserve_execution(
                first,
                start,
                end,
                is_synthetic=True,
                pipeline_version=version,
            )

            assert duplicate["status"] == "ALREADY_PROCESSED"
            assert duplicate["execution_id"] == execution_id

            print("Completed window skipped")
            print("PASS")

            print("\n=== TEST 7: Reporting view ===")

            with first.cursor(
                row_factory=dict_row
            ) as cursor:
                cursor.execute(
                    """
                    SELECT *
                    FROM public.v_ml_execution_stats
                    WHERE is_synthetic = TRUE
                    """
                )

                stats = cursor.fetchone()

                assert stats is not None
                assert stats["successful_executions"] >= 1
                assert stats["total_received_logs"] >= 100

            print("Execution statistics:", stats)
            print("PASS")

        finally:
            first.rollback()
            second.rollback()

        print("\n=== TEST 8: Database cleanup ===")

        with second.cursor() as cursor:
            cursor.execute(
                """
                SELECT COUNT(*)
                FROM public.ml_execution
                WHERE pipeline_version = %s
                """,
                (version,),
            )

            assert cursor.fetchone()[0] == 0

        print("No persistent test execution")
        print("PASS")

    print("\n8/8 TESTS PASSED")
    print("ML EXECUTION DATABASE INTEGRATION PASSED")


if __name__ == "__main__":
    main()
