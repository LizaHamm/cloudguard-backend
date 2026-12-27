
"""End-to-end ML inference and transactional ticket creation."""

import getpass
import uuid
from pathlib import Path

import pandas as pd
import psycopg

from app.ml.inference_pipeline import InferencePipeline
from app.ml.collector import insert_log
from app.ml.technician_repository import recommend_for_service
from app.ml.prediction_repository import (
    build_correlation_key,
    persist_prediction,
    create_incident_from_prediction,
)


DATA_DIR = Path("data/ml")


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

    print("CloudGuard ML end-to-end integration")

    # Run the actual trained models.
    pipeline = InferencePipeline()

    features = pd.read_csv(
        DATA_DIR / "holdout_features.csv"
    )

    assert features["is_synthetic"].all()
    assert not pipeline.automatic_ticket_creation_enabled

    predictions = pipeline.predict(features)

    candidates = predictions.loc[
        (predictions["action"] == "TICKET_CANDIDATE")
        & (predictions["predicted_priority"] == "HIGH")
    ]

    assert not candidates.empty

    candidate = candidates.iloc[0]

    service_id = int(candidate["service_id"])

    window_start = pd.to_datetime(
        candidate["window_start"],
        utc=True,
    )

    window_end = pd.to_datetime(
        candidate["window_end"],
        utc=True,
    )

    print("\n--- REAL MODEL INFERENCE ---")
    print("Service ID:", service_id)
    print("Window:", window_start)
    print("Decision:", candidate["decision"])
    print("Priority:", candidate["predicted_priority"])
    print("Anomaly score:", candidate["anomaly_score"])
    print("Confidence:", candidate["confidence"])
    print("Action:", candidate["action"])

    # Retrieve a representative log from the same window.
    logs = pd.read_csv(
        DATA_DIR / "holdout_processed_logs.csv"
    )

    assert logs["is_synthetic"].all()

    logs["logged_at"] = pd.to_datetime(
        logs["logged_at"],
        utc=True,
    )

    window_logs = logs.loc[
        (logs["service_id"] == service_id)
        & (logs["logged_at"] >= window_start)
        & (logs["logged_at"] < window_end)
    ].copy()

    assert not window_logs.empty

    severity_rank = {
        "UNKNOWN": 0,
        "DEBUG": 1,
        "INFO": 2,
        "WARNING": 3,
        "ERROR": 4,
        "CRITICAL": 5,
    }

    window_logs["severity_rank"] = (
        window_logs["severity"]
        .map(severity_rank)
        .fillna(0)
    )

    representative = window_logs.sort_values(
        ["severity_rank", "logged_at", "fingerprint"],
        ascending=[False, True, True],
    ).iloc[0]

    log = {
        "source": representative["source"],
        "logged_at": representative[
            "logged_at"
        ].to_pydatetime(),
        "severity": representative["severity"],
        "message": representative["message"],
        "service_id": service_id,
        "http_status": (
            int(representative["http_status"])
            if pd.notna(representative["http_status"])
            else None
        ),
        "response_time_ms": (
            float(representative["response_time_ms"])
            if pd.notna(
                representative["response_time_ms"]
            )
            else None
        ),
        "fingerprint": representative["fingerprint"],
        "is_synthetic": True,
    }

    print("Representative log:", log["source"])
    print("Severity:", log["severity"])
    print("Logs in window:", len(window_logs))

    password = getpass.getpass(
        "Local cloudguard_owner password: "
    )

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

            # Explicit local-only test authorization.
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

            recommendation = recommend_for_service(
                connection,
                service_id,
                candidate["predicted_priority"],
            )

            technician_id = (
                recommendation.technician_id
                if recommendation is not None
                else None
            )

            log_id = insert_log(connection, log)

            assert log_id is not None

            # Isolated correlation namespace for this test.
            correlation = build_correlation_key(
                service_id,
                log["source"],
                f"e2e-test-{uuid.uuid4().hex}",
            )

            prediction_id, inserted = persist_prediction(
                connection,
                log_id=log_id,
                model_name="CloudGuardMLPipeline",
                model_version="1.0.0",
                is_anomaly=True,
                anomaly_score=float(
                    candidate["anomaly_score"]
                ),
                predicted_priority=candidate[
                    "predicted_priority"
                ],
                confidence=float(
                    candidate["confidence"]
                ),
                recommended_technician_id=technician_id,
                window_start=window_start.to_pydatetime(),
                window_end=window_end.to_pydatetime(),
                correlation_key=correlation,
            )

            assert inserted

            title = (
                "ML demo - Anomaly detected - "
                f"{candidate['predicted_priority']}"
            )

            description = (
                "Synthetic end-to-end integration test. "
                f"Service ID: {service_id}. "
                f"Window: {window_start}. "
                f"Anomaly score: "
                f"{candidate['anomaly_score']:.4f}. "
                f"Priority confidence: "
                f"{candidate['confidence']:.4f}. "
                f"Source: {log['source']}."
            )

            incident_id = create_incident_from_prediction(
                connection,
                prediction_id,
                title,
                description,
                enabled=True,
            )

            repeated_id = create_incident_from_prediction(
                connection,
                prediction_id,
                title,
                description,
                enabled=True,
            )

            assert incident_id == repeated_id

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
                candidate["predicted_priority"],
                "OPEN",
                technician_id,
            )

            print("\n--- AUTOMATIC INCIDENT ---")
            print("Log ID:", log_id)
            print("Prediction ID:", prediction_id)
            print("Incident ID:", incident_id)
            print("Source:", incident[0])
            print("Priority:", incident[1])
            print("Status:", incident[2])
            print("Assigned technician ID:", incident[3])
            print("Repeated creation: SAME INCIDENT")

            connection.execute("RESET ROLE")

            during = get_counts(connection)

            assert during == tuple(
                value + 1 for value in before
            )

            history = connection.execute(
                """
                SELECT action
                FROM public.incident_history
                WHERE incident_id = %s
                ORDER BY id
                """,
                (incident_id,),
            ).fetchall()

            actions = [row[0] for row in history]

            assert "CREATED" in actions

            if technician_id is not None:
                assert "ASSIGNMENT_CHANGED" in actions

            print("History:", actions)
            print("End-to-end integration: OK")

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

        print("\n--- FINAL VALIDATION ---")
        print("Rollback: OK")
        print("Initial counts:", before)
        print("Final counts:", after)
        print("Synthetic protection restored: OK")
        print("Production automation: DISABLED")
        print("Persistent test incidents: 0")
        print("ML END-TO-END TEST PASSED")


if __name__ == "__main__":
    main()
