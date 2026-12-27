
import hashlib
from datetime import datetime, timedelta, timezone

from psycopg.rows import dict_row


PIPELINE_VERSION = "1.0.0-policy2.0.0"

WINDOW_MINUTES = 5
DEFAULT_DELAY_SECONDS = 60

COUNTER_FIELDS = (
    "received_logs",
    "rejected_logs",
    "inserted_logs",
    "duplicate_logs",
    "analyzed_windows",
    "normal_windows",
    "suspect_windows",
    "anomaly_windows",
    "inserted_predictions",
    "duplicate_predictions",
    "manual_reviews",
    "ticket_candidates",
    "blocked_tickets",
    "linked_incidents",
)


def latest_completed_window(
    now=None,
    delay_seconds=DEFAULT_DELAY_SECONDS,
):
    if now is None:
        now = datetime.now(timezone.utc)

    if now.tzinfo is None:
        raise ValueError("Timezone required")

    if type(delay_seconds) is not int or delay_seconds < 0:
        raise ValueError("Invalid collection delay")

    effective_time = (
        now.astimezone(timezone.utc)
        - timedelta(seconds=delay_seconds)
    )

    window_end = effective_time.replace(
        minute=(
            effective_time.minute // WINDOW_MINUTES
        ) * WINDOW_MINUTES,
        second=0,
        microsecond=0,
    )

    window_start = window_end - timedelta(
        minutes=WINDOW_MINUTES
    )

    return window_start, window_end


def validate_window(window_start, window_end):
    if (
        window_start.tzinfo is None
        or window_end.tzinfo is None
    ):
        raise ValueError("Timezone required")

    if window_end - window_start != timedelta(minutes=5):
        raise ValueError("Window must last five minutes")

    if window_start.timestamp() % 300 != 0:
        raise ValueError("Window must be aligned")


def execution_lock_key(
    pipeline_version,
    window_start,
    window_end,
    is_synthetic,
):
    validate_window(window_start, window_end)

    if type(is_synthetic) is not bool:
        raise ValueError("Invalid synthetic flag")

    identity = "|".join([
        pipeline_version,
        window_start.astimezone(timezone.utc).isoformat(),
        window_end.astimezone(timezone.utc).isoformat(),
        str(is_synthetic),
    ])

    digest = hashlib.sha256(
        identity.encode("utf-8")
    ).digest()

    return int.from_bytes(
        digest[:8],
        byteorder="big",
        signed=True,
    )


def reserve_execution(
    connection,
    window_start,
    window_end,
    *,
    is_synthetic=False,
    pipeline_version=PIPELINE_VERSION,
):
    key = execution_lock_key(
        pipeline_version,
        window_start,
        window_end,
        is_synthetic,
    )

    with connection.cursor(
        row_factory=dict_row
    ) as cursor:

        cursor.execute(
            "SELECT pg_try_advisory_xact_lock(%s) AS acquired",
            (key,),
        )

        if not cursor.fetchone()["acquired"]:
            return {
                "status": "BUSY",
                "execution_id": None,
            }

        cursor.execute(
            """
            SELECT id, status
            FROM public.ml_execution
            WHERE pipeline_version = %s
              AND window_start = %s
              AND window_end = %s
              AND is_synthetic = %s
            FOR UPDATE
            """,
            (
                pipeline_version,
                window_start,
                window_end,
                is_synthetic,
            ),
        )

        existing = cursor.fetchone()

        if existing and existing["status"] == "SUCCESS":
            return {
                "status": "ALREADY_PROCESSED",
                "execution_id": existing["id"],
            }

        if existing:
            cursor.execute(
                """
                UPDATE public.ml_execution
                SET status = 'RUNNING',
                    started_at = clock_timestamp(),
                    finished_at = NULL,
                    error_message = NULL,
                    attempt_count = attempt_count + 1
                WHERE id = %s
                RETURNING id
                """,
                (existing["id"],),
            )
        else:
            cursor.execute(
                """
                INSERT INTO public.ml_execution (
                    pipeline_version,
                    window_start,
                    window_end,
                    is_synthetic
                )
                VALUES (%s, %s, %s, %s)
                RETURNING id
                """,
                (
                    pipeline_version,
                    window_start,
                    window_end,
                    is_synthetic,
                ),
            )

        return {
            "status": "RESERVED",
            "execution_id": cursor.fetchone()["id"],
        }


def validate_counters(result):
    counters = {}

    for field in COUNTER_FIELDS:
        value = result[field]

        if type(value) is not int or value < 0:
            raise ValueError(
                f"Invalid counter: {field}"
            )

        counters[field] = value

    return counters


def finish_success(connection, execution_id, result):
    counters = validate_counters(result)

    assignments = ", ".join(
        f"{field} = %s"
        for field in COUNTER_FIELDS
    )

    values = [
        counters[field]
        for field in COUNTER_FIELDS
    ]

    with connection.cursor() as cursor:
        cursor.execute(
            f"""
            UPDATE public.ml_execution
            SET status = 'SUCCESS',
                finished_at = clock_timestamp(),
                error_message = NULL,
                {assignments}
            WHERE id = %s
              AND status = 'RUNNING'
            """,
            (*values, execution_id),
        )

        if cursor.rowcount != 1:
            raise RuntimeError(
                "Execution is not running"
            )


def finish_failure(
    connection,
    execution_id,
    error_message,
):
    message = str(error_message).strip()[:2000]

    if not message:
        message = "Unknown execution error"

    with connection.cursor() as cursor:
        cursor.execute(
            """
            UPDATE public.ml_execution
            SET status = 'FAILED',
                finished_at = clock_timestamp(),
                error_message = %s
            WHERE id = %s
              AND status = 'RUNNING'
            """,
            (message, execution_id),
        )

        if cursor.rowcount != 1:
            raise RuntimeError(
                "Execution is not running"
            )
