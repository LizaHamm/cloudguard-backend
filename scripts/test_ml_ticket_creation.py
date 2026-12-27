
"""Transactional local integration test for ML tickets."""

import getpass
import uuid
from datetime import datetime, timezone, timedelta

import psycopg

from app.ml.parser import parse_log
from app.ml.collector import insert_log
from app.ml.technician_repository import (
    recommend_for_service,
)
from app.ml.prediction_repository import (
    build_correlation_key,
    persist_prediction,
    create_incident_from_prediction,
)


def get_counts(connection):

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

    password = getpass.getpass(
        "Local cloudguard_owner password: "
    )

    marker = uuid.uuid4().hex

    with psycopg.connect(
        host="127.0.0.1",
        port=15433,
        dbname="cloudguard",
        user="cloudguard_owner",
        password=password,
        connect_timeout=5,
    ) as connection:

        before = get_counts(connection)

        try:

            setting = connection.execute(
                """
                SELECT allow_synthetic_incidents
                FROM public.ml_settings
                WHERE id = 1
                """
            ).fetchone()[0]

            assert setting is False

            print("Synthetic protection: ENABLED")

            service_id = connection.execute(
                """
                SELECT id
                FROM public.service
                ORDER BY id
                LIMIT 1
                """
            ).fetchone()[0]

            connection.execute(
                "SET LOCAL ROLE cloudguard_ml"
            )

            recommendation = recommend_for_service(
                connection,
                service_id,
                "HIGH",
            )

            assert recommendation is not None

            technician_id = recommendation.technician_id

            print(
                "Recommended technician:",
                recommendation.technician_name,
            )

            start = datetime.now(
                timezone.utc
            ).replace(
                second=0,
                microsecond=0,
            )

            end = start + timedelta(minutes=5)

            correlation = build_correlation_key(
                service_id,
                "BACKEND",
                f"demo-http-503-{marker}",
            )

            prediction_ids = []

            for number in [1, 2]:

                timestamp = (
                    start + timedelta(seconds=number)
                ).isoformat()

                raw = (
                    f'{timestamp} ERROR: '
                    f'127.0.0.1:12345 - '
                    f'"GET /api/demo HTTP/1.1" '
                    f'503 Service Unavailable '
                    f'duration_ms=3500 '
                    f'test={marker}-{number}'
                )

                log = parse_log(
                    raw,
                    "BACKEND",
                    service_id=service_id,
                    is_synthetic=True,
                )

                log_id = insert_log(
                    connection,
                    log,
                )

                assert log_id is not None

                parameters = {
                    "log_id": log_id,
                    "model_name": "CloudGuardIntegrationTest",
                    "model_version": "test-1",
                    "is_anomaly": True,
                    "anomaly_score": 0.85,
                    "predicted_priority": "HIGH",
                    "confidence": 0.95,
                    "recommended_technician_id": technician_id,
                    "window_start": start,
                    "window_end": end,
                    "correlation_key": correlation,
                }

                prediction_id, inserted = persist_prediction(
                    connection,
                    **parameters,
                )

                assert inserted

                duplicate_id, inserted_again = (
                    persist_prediction(
                        connection,
                        **parameters,
                    )
                )

                assert duplicate_id == prediction_id
                assert not inserted_again

                prediction_ids.append(prediction_id)

            print("Logs inserted: 2")
            print("Predictions inserted: 2")
            print("Prediction idempotency: OK")

            title = "ML test - Service unavailable"

            description = (
                "Synthetic integration test. "
                "Repeated HTTP 503 responses."
            )

            try:

                create_incident_from_prediction(
                    connection,
                    prediction_ids[0],
                    title,
                    description,
                )

            except PermissionError:

                print("Application safety gate: OK")

            else:

                raise AssertionError(
                    "Application safety gate failed"
                )

            try:

                with connection.transaction():

                    create_incident_from_prediction(
                        connection,
                        prediction_ids[0],
                        title,
                        description,
                        enabled=True,
                    )

            except psycopg.errors.RaiseException as error:

                assert (
                    "synthetique" in str(error).lower()
                )

                print("Database synthetic protection: OK")

            else:

                raise AssertionError(
                    "Database safety gate failed"
                )

            connection.execute("RESET ROLE")

            connection.execute(
                """
                UPDATE public.ml_settings
                SET allow_synthetic_incidents = true
                WHERE id = 1
                """
            )

            connection.execute(
                "SET LOCAL ROLE cloudguard_ml"
            )

            incident_ids = []

            for prediction_id in prediction_ids:

                incident_id = (
                    create_incident_from_prediction(
                        connection,
                        prediction_id,
                        title,
                        description,
                        enabled=True,
                    )
                )

                incident_ids.append(incident_id)

            assert incident_ids[0] == incident_ids[1]

            incident_id = incident_ids[0]

            incident = connection.execute(
                """
                SELECT
                    source,
                    priority,
                    status,
                    assigned_to
                FROM public.incident
                WHERE id = %s
                """,
                (incident_id,),
            ).fetchone()

            assert incident == (
                "ML",
                "HIGH",
                "OPEN",
                technician_id,
            )

            linked = connection.execute(
                """
                SELECT COUNT(*)
                FROM public.ml_prediction
                WHERE incident_id = %s
                """,
                (incident_id,),
            ).fetchone()[0]

            assert linked == 2

            print("\n--- CREATED INCIDENT ---")
            print("Incident ID:", incident_id)
            print("Source:", incident[0])
            print("Priority:", incident[1])
            print("Status:", incident[2])
            print("Assigned technician ID:", incident[3])
            print("Linked predictions:", linked)
            print("Incident deduplication: OK")

            connection.execute("RESET ROLE")

            history = connection.execute(
                """
                SELECT action
                FROM public.incident_history
                WHERE incident_id = %s
                ORDER BY id
                """,
                (incident_id,),
            ).fetchall()

            actions = [
                row[0] for row in history
            ]

            assert "CREATED" in actions
            assert "ASSIGNMENT_CHANGED" in actions

            print("History:", actions)
            print("Incident history: OK")

            during = get_counts(connection)

            assert during[0] == before[0] + 2
            assert during[1] == before[1] + 2
            assert during[2] == before[2] + 1
            assert during[3] == before[3] + 1

            print("Exactly one incident created: OK")

        finally:

            connection.rollback()

        after = get_counts(connection)

        assert after == before

        restored = connection.execute(
            """
            SELECT allow_synthetic_incidents
            FROM public.ml_settings
            WHERE id = 1
            """
        ).fetchone()[0]

        assert restored is False

        print("\nRollback: OK")
        print("Initial database counts:", before)
        print("Final database counts:", after)
        print("Synthetic protection restored: OK")
        print("Persistent test incidents: 0")
        print("ML ticket integration completed")


if __name__ == "__main__":
    main()
