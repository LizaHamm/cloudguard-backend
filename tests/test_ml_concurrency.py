
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest


def create_prediction(conn, label, correlation_key):
    fingerprint = uuid.uuid4().hex + uuid.uuid4().hex

    log_id = conn.execute(
        """
        INSERT INTO public.system_log (
            source, logged_at, severity, message,
            service_id, http_status, fingerprint,
            is_synthetic
        )
        VALUES (
            'BACKEND', now(), 'ERROR', %s,
            1, 503, %s, true
        )
        RETURNING id
        """,
        (f"Concurrency test {label}", fingerprint),
    ).fetchone()[0]

    prediction_id = conn.execute(
        """
        INSERT INTO public.ml_prediction (
            log_id, model_name, model_version,
            is_anomaly, anomaly_score,
            predicted_priority, confidence,
            recommended_technician_id, correlation_key
        )
        VALUES (
            %s, 'IsolationForest', 'concurrency-test-v1',
            true, -0.45, 'CRITICAL', 0.96, 2, %s
        )
        RETURNING id
        """,
        (log_id, correlation_key),
    ).fetchone()[0]

    return log_id, prediction_id


def create_ticket(conn, prediction_id, label):
    return conn.execute(
        """
        SELECT public.create_ml_incident(%s, %s, %s)
        """,
        (
            prediction_id,
            f"Concurrency test {label}",
            "Automated concurrent ticket creation test",
        ),
    ).fetchone()[0]


def test_concurrent_ml_ticket_creation():
    dsn = os.getenv("ML_TEST_DATABASE_URL")

    if not dsn:
        pytest.skip("ML_TEST_DATABASE_URL is not configured")

    correlation_key = uuid.uuid4().hex + uuid.uuid4().hex
    log_ids = []

    with psycopg.connect(dsn, autocommit=True) as observer:

        # Protection : execution uniquement sur une base de test.
        is_ci = os.getenv("GITHUB_ACTIONS") == "true"

        expected_port = 5432 if is_ci else 15433
        expected_database = "cloudguard_ci" if is_ci else "cloudguard"

        assert observer.info.host == "127.0.0.1"
        assert observer.info.port == expected_port
        assert observer.info.dbname == expected_database
        assert observer.info.user == "cloudguard_owner"

        print(
            "Test environment:",
            "GitHub Actions" if is_ci else "Local Docker"
        )
        # Sauvegarder la configuration de securite initiale.
        initial_setting = observer.execute(
            """
            SELECT allow_synthetic_incidents
            FROM public.ml_settings
            WHERE id = 1
            """
        ).fetchone()[0]

        assert initial_setting is False, (
            "Synthetic protection must be enabled before testing"
        )

        print("\nInitial secure configuration: OK")

        try:
            # Activer temporairement le mode test.
            # L'autocommit rend la configuration visible
            # aux deux connexions concurrentes.
            observer.execute(
                """
                UPDATE public.ml_settings
                SET allow_synthetic_incidents = true
                WHERE id = 1
                """
            )

            print("Synthetic test mode enabled.")

            with (
                psycopg.connect(dsn) as conn_a,
                psycopg.connect(dsn) as conn_b,
            ):
                conn_a.execute("SET LOCAL ROLE cloudguard_ml")
                conn_b.execute("SET LOCAL ROLE cloudguard_ml")

                conn_a.execute(
                    "SET LOCAL statement_timeout = '15s'"
                )
                conn_b.execute(
                    "SET LOCAL statement_timeout = '15s'"
                )

                pid_a = conn_a.info.backend_pid
                pid_b = conn_b.info.backend_pid

                assert pid_a != pid_b

                print(f"\nSession A PID: {pid_a}")
                print(f"Session B PID: {pid_b}")

                log_a, prediction_a = create_prediction(
                    conn_a, "A", correlation_key
                )
                log_ids.append(log_a)

                log_b, prediction_b = create_prediction(
                    conn_b, "B", correlation_key
                )
                log_ids.append(log_b)

                incident_a = create_ticket(
                    conn_a, prediction_a, "A"
                )

                print(f"Incident A: {incident_a}")

                with ThreadPoolExecutor(max_workers=1) as pool:
                    future_b = pool.submit(
                        create_ticket,
                        conn_b,
                        prediction_b,
                        "B",
                    )

                    try:
                        deadline = time.monotonic() + 5
                        blocked = False

                        while time.monotonic() < deadline:
                            blockers = observer.execute(
                                "SELECT pg_blocking_pids(%s)",
                                (pid_b,),
                            ).fetchone()[0]

                            if pid_a in blockers:
                                blocked = True
                                break

                            if future_b.done():
                                break

                            time.sleep(0.1)

                        assert blocked, (
                            "Session B was not blocked by session A"
                        )

                        print("Session B blocked by session A: OK")

                        conn_a.commit()

                        incident_b = future_b.result(timeout=20)

                        print(f"Incident B: {incident_b}")

                        assert incident_a == incident_b

                        conn_b.commit()

                    finally:
                        conn_a.rollback()

            # Verifier qu'un seul ticket a ete cree.
            ticket_count = observer.execute(
                """
                SELECT COUNT(*)
                FROM public.incident
                WHERE source = 'ML'
                  AND correlation_key = %s
                """,
                (correlation_key,),
            ).fetchone()[0]

            prediction_count, linked_incidents = observer.execute(
                """
                SELECT COUNT(*), COUNT(DISTINCT incident_id)
                FROM public.ml_prediction
                WHERE correlation_key = %s
                """,
                (correlation_key,),
            ).fetchone()

            print(f"Total tickets: {ticket_count}")
            print(f"Total predictions: {prediction_count}")
            print(f"Distinct linked incidents: {linked_incidents}")

            assert ticket_count == 1
            assert prediction_count == 2
            assert linked_incidents == 1

        finally:
            # Restaurer la protection avant le nettoyage.
            # Cette operation est independante de la transaction
            # de suppression des donnees de test.
            observer.execute(
                """
                UPDATE public.ml_settings
                SET allow_synthetic_incidents = %s
                WHERE id = 1
                """,
                (initial_setting,),
            )

            print("Synthetic protection restored.")

            # Verifier immediatement la configuration restauree.
            restored_setting = observer.execute(
                """
                SELECT allow_synthetic_incidents
                FROM public.ml_settings
                WHERE id = 1
                """
            ).fetchone()[0]

            assert restored_setting is False

            print("Secure configuration verified: OK")

            # Nettoyage cible des donnees de ce test uniquement.
            with observer.transaction():
                observer.execute(
                    """
                    DELETE FROM public.incident_history
                    WHERE incident_id IN (
                        SELECT id FROM public.incident
                        WHERE source = 'ML'
                          AND correlation_key = %s
                    )
                    """,
                    (correlation_key,),
                )

                observer.execute(
                    """
                    DELETE FROM public.ml_prediction
                    WHERE correlation_key = %s
                    """,
                    (correlation_key,),
                )

                observer.execute(
                    """
                    DELETE FROM public.incident
                    WHERE source = 'ML'
                      AND correlation_key = %s
                    """,
                    (correlation_key,),
                )

                observer.execute(
                    """
                    DELETE FROM public.system_log
                    WHERE id = ANY(%s)
                      AND is_synthetic = true
                    """,
                    (log_ids,),
                )

            print("Synthetic test data cleaned.")
