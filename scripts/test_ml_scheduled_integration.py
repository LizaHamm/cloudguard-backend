
"""Local integration test of the scheduled ML pipeline."""

import getpass
import uuid
from datetime import datetime, timedelta, timezone

import psycopg

from app.ml.scheduled_runner import execute_window
from app.ml.service_repository import resolve_targets
from app.ml.worker import MLWorker


TARGETS = [
    {
        "source": "BACKEND",
        "selector": "app=cloudguard-backend",
        "container": "backend",
        "service_name": "CloudGuard Backend",
    }
]


START = datetime(
    2026, 12, 27, 9, 0,
    tzinfo=timezone.utc,
)

END = START + timedelta(minutes=5)


class SimulatedCollector:

    def collect(self, targets, window_start, window_end):
        service_id = targets[0]["service_id"]

        records = []

        for index in range(20):

            timestamp = window_start + timedelta(
                seconds=index * 3
            )

            records.append({
                "raw_log": (
                    f"{timestamp.isoformat()} "
                    'ERROR: 127.0.0.1:12345 - '
                    '"GET /api/test HTTP/1.1" '
                    "503 Service Unavailable "
                    "response_time_ms=3500 "
                    f"test_id={uuid.uuid4().hex}"
                ),
                "source": "BACKEND",
                "service_id": service_id,
                "is_synthetic": True,
            })

        return {
            "records": records,
            "rejected_logs": 0,
        }


class FailingWorker:

    def __init__(self, worker):
        self.worker = worker

    def process(self, connection, records, **kwargs):

        self.worker.process(
            connection,
            records,
            create_tickets=False,
        )

        raise RuntimeError(
            "Simulated failure after database writes"
        )


def get_counts(connection):

    return connection.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM public.system_log),
            (SELECT COUNT(*) FROM public.ml_prediction),
            (SELECT COUNT(*) FROM public.incident),
            (SELECT COUNT(*) FROM public.ml_execution)
        """
    ).fetchone()


def main():

    password = getpass.getpass(
        "Local cloudguard_ml password: "
    )

    version = f"integration-{uuid.uuid4().hex}"

    with psycopg.connect(
        host="127.0.0.1",
        port=15433,
        dbname="cloudguard",
        user="cloudguard_ml",
        password=password,
        connect_timeout=5,
    ) as connection:

        initial_counts = get_counts(connection)

        targets = resolve_targets(
            connection,
            TARGETS,
        )

        connection.rollback()

        worker = MLWorker(
            model_dir="models",
        )

        collector = SimulatedCollector()

        print("\n=== TEST 1: Full scheduled pipeline ===")

        report = execute_window(
            connection,
            collector,
            worker,
            targets,
            START,
            END,
            is_synthetic=True,
            pipeline_version=version,
            dry_run=True,
        )

        assert report["status"] == "SUCCESS"
        assert report["database_committed"] is False
        assert report["automatic_ticket_creation"] is False

        result = report["result"]

        assert result["received_logs"] == 20
        assert result["inserted_logs"] == 20
        assert result["analyzed_windows"] == 1
        assert result["inserted_predictions"] == 1
        assert result["linked_incidents"] == 0

        for key, value in result.items():
            print(f"{key}: {value}")

        print("PASS")

        print("\n=== TEST 2: Dry-run rollback ===")

        assert get_counts(connection) == initial_counts

        connection.rollback()

        print("No persistent database changes")
        print("PASS")

        print("\n=== TEST 3: Failure after database writes ===")

        report = execute_window(
            connection,
            collector,
            FailingWorker(worker),
            targets,
            START,
            END,
            is_synthetic=True,
            pipeline_version=version,
            dry_run=True,
        )

        assert report["status"] == "FAILED"
        assert report["error_type"] == "RuntimeError"
        assert report["database_committed"] is False

        print("Failure correctly handled")
        print("PASS")

        print("\n=== TEST 4: Database integrity ===")

        final_counts = get_counts(connection)

        assert final_counts == initial_counts

        connection.rollback()

        print("Initial counts:", initial_counts)
        print("Final counts:  ", final_counts)

        print("PASS")

    print("\n4/4 TESTS PASSED")
    print("ML SCHEDULED INTEGRATION PASSED")


if __name__ == "__main__":
    main()

