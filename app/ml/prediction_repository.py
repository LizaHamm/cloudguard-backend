
"""Persist ML predictions and create incidents securely."""

import hashlib
import math


INSERT_PREDICTION_SQL = """
INSERT INTO public.ml_prediction (
    log_id,
    model_name,
    model_version,
    is_anomaly,
    anomaly_score,
    predicted_priority,
    confidence,
    recommended_technician_id,
    window_start,
    window_end,
    correlation_key
)
VALUES (
    %s, %s, %s, %s, %s, %s,
    %s, %s, %s, %s, %s
)
ON CONFLICT ON CONSTRAINT
    ml_prediction_analysis_unique
DO NOTHING
RETURNING id
"""


FIND_PREDICTION_SQL = """
SELECT id
FROM public.ml_prediction
WHERE log_id = %s
  AND model_name = %s
  AND model_version = %s
  AND window_start IS NOT DISTINCT FROM %s
  AND window_end IS NOT DISTINCT FROM %s
"""


def build_correlation_key(
    service_id,
    source,
    fault_signature,
):

    if service_id <= 0:
        raise ValueError("Invalid service ID")

    source = source.strip().upper()
    signature = fault_signature.strip().lower()

    if not source or not signature:
        raise ValueError("Missing fault signature")

    value = f"{service_id}|{source}|{signature}"

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


def persist_prediction(
    connection,
    *,
    log_id,
    model_name,
    model_version,
    is_anomaly,
    anomaly_score,
    predicted_priority=None,
    confidence=None,
    recommended_technician_id=None,
    window_start=None,
    window_end=None,
    correlation_key=None,
):

    if log_id <= 0:
        raise ValueError("Invalid log ID")

    if not math.isfinite(anomaly_score):
        raise ValueError("Invalid anomaly score")

    if not 0 <= anomaly_score <= 1:
        raise ValueError("Anomaly score out of range")

    if predicted_priority not in {
        None, "LOW", "MEDIUM", "HIGH", "CRITICAL"
    }:
        raise ValueError("Invalid priority")

    if confidence is not None:

        if (
            not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise ValueError("Invalid confidence")

    if not is_anomaly and any(
        value is not None
        for value in [
            predicted_priority,
            confidence,
            recommended_technician_id,
            correlation_key,
        ]
    ):
        raise ValueError(
            "Normal prediction contains anomaly data"
        )

    if (window_start is None) != (window_end is None):
        raise ValueError("Incomplete time window")

    if (
        window_start is not None
        and window_end <= window_start
    ):
        raise ValueError("Invalid time window")

    with connection.cursor() as cursor:

        cursor.execute(
            INSERT_PREDICTION_SQL,
            (
                log_id,
                model_name,
                model_version,
                is_anomaly,
                anomaly_score,
                predicted_priority,
                confidence,
                recommended_technician_id,
                window_start,
                window_end,
                correlation_key,
            ),
        )

        row = cursor.fetchone()

        if row is not None:
            return row[0], True

        cursor.execute(
            FIND_PREDICTION_SQL,
            (
                log_id,
                model_name,
                model_version,
                window_start,
                window_end,
            ),
        )

        row = cursor.fetchone()

        if row is None:
            raise RuntimeError(
                "Existing prediction not found"
            )

        return row[0], False


def create_incident_from_prediction(
    connection,
    prediction_id,
    title,
    description,
    *,
    enabled=False,
):

    if not enabled:
        raise PermissionError(
            "Automatic incident creation is disabled"
        )

    if prediction_id <= 0:
        raise ValueError("Invalid prediction ID")

    if not title.strip() or len(title) > 180:
        raise ValueError("Invalid incident title")

    if not description.strip() or len(description) > 4000:
        raise ValueError("Invalid incident description")

    with connection.cursor() as cursor:

        cursor.execute(
            """
            SELECT public.create_ml_incident(
                %s, %s, %s
            )
            """,
            (
                prediction_id,
                title,
                description,
            ),
        )

        return cursor.fetchone()[0]
