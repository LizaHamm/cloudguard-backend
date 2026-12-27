
"""Transactional integration test for the ML batch worker."""

import getpass
import json
from pathlib import Path

import pandas as pd
import psycopg

from app.ml.worker import MLWorker


def counts(connection):

    return connection.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM public.system_log),
            (SELECT COUNT(*) FROM public.ml_prediction),
            (SELECT COUNT(*) FROM public.incident),
            (
                SELECT COUNT(*)
                FROM public.incident
                WHERE source = 'ML'
            )
        """
    ).fetchone()


def main():

    print("Loading synthetic holdout logs...")

    dataset = pd.read_csv(
        Path("data/ml/holdout_logs.csv")
    )

    assert dataset["is_synthetic"].all()

    records = [
        {
            "raw_log": row.raw_log,
            "source": row.source,
            "service_id": int(row.service_id),
            "is_synthetic": True,
        }
        for row in dataset.itertuples(index=False)
    ]

    worker = MLWorker()

    assert not (
        worker.pipeline.automatic_ticket_creation_enabled
    )

    password = getpass.getpass(
        "Local cloudguard_ml password: "
    )

    with psycopg.connect(
        host="127.0.0.1",
        port=15433,
        dbname="cloudguard",
        user="cloudguard_ml",
        password=password,
        connect_timeout=5,
    ) as connection:

        before = counts(connection)

        try:

            print("\n--- FIRST BATCH ---")

            first = worker.process(
                connection,
                records,
                create_tickets=False,
            )

            print(json.dumps(first, indent=2))

            assert first["received_logs"] == 10000
            assert first["rejected_logs"] == 0
            assert first["inserted_logs"] == 10000
            assert first["analyzed_windows"] == 4653
            assert first["normal_windows"] == 4364
            assert first["suspect_windows"] == 192
            assert first["anomaly_windows"] == 97
            assert first["ticket_candidates"] == 89
            assert first["inserted_predictions"] == 4653
            assert first["linked_incidents"] == 0

            during = counts(connection)

            assert during == (
                before[0] + 10000,
                before[1] + 4653,
                before[2],
                before[3],
            )

            print("Database persistence: OK")

            print("\n--- REPLAY SAME BATCH ---")

            second = worker.process(
                connection,
                records,
                create_tickets=True,
            )

            print(json.dumps(second, indent=2))

            assert second["inserted_logs"] == 0
            assert second["duplicate_logs"] == 10000
            assert second["inserted_predictions"] == 0
            assert second["duplicate_predictions"] == 4653
            assert second["linked_incidents"] == 0

            assert counts(connection) == during

            print("Batch idempotency: OK")
            print("Automatic ticket protection: OK")

        finally:

            connection.rollback()

        after = counts(connection)

        assert after == before

        print("\n--- FINAL VALIDATION ---")
        print("Initial counts:", before)
        print("Final counts:", after)
        print("Rollback: OK")
        print("Persistent test incidents: 0")
        print("ML WORKER INTEGRATION PASSED")


if __name__ == "__main__":
    main()
