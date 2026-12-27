
"""Collecte et stockage securise des logs CloudGuard."""

import math
from dataclasses import dataclass

from app.ml.parser import parse_log


INSERT_LOG_SQL = """
    INSERT INTO public.system_log (
        source,
        logged_at,
        severity,
        message,
        service_id,
        http_status,
        response_time_ms,
        fingerprint,
        is_synthetic
    )
    VALUES (
        %(source)s,
        %(logged_at)s,
        %(severity)s,
        %(message)s,
        %(service_id)s,
        %(http_status)s,
        %(response_time_ms)s,
        %(fingerprint)s,
        %(is_synthetic)s
    )
    ON CONFLICT (fingerprint)
    DO NOTHING
    RETURNING id
"""


@dataclass
class CollectionResult:
    """Statistiques d'une operation de collecte."""

    total: int = 0
    inserted: int = 0
    duplicates: int = 0
    rejected: int = 0


def sanitize_message(log):
    """Construit un resume sans contenu brut sensible."""

    parts = ["CloudGuard technical log"]

    severity = log.get("severity")

    if severity in {
        "DEBUG", "INFO", "WARNING",
        "ERROR", "CRITICAL", "UNKNOWN",
    }:
        parts.append(f"severity={severity}")

    method = log.get("http_method")

    if method in {
        "GET", "POST", "PUT", "PATCH",
        "DELETE", "HEAD", "OPTIONS",
    }:
        parts.append(f"method={method}")

    status = log.get("http_status")

    if type(status) is int and 100 <= status <= 599:
        parts.append(f"http_status={status}")

    latency = log.get("response_time_ms")

    if (
        type(latency) in (int, float)
        and math.isfinite(latency)
        and latency >= 0
    ):
        parts.append(f"response_time_ms={latency:.2f}")

    if log.get("is_healthcheck") is True:
        parts.append("healthcheck=true")

    if log.get("source") == "POSTGRESQL":

        message = str(log.get("message", "")).lower()

        categories = (
            (
                "connection_saturation",
                (
                    "too many connections",
                    "pool exhausted",
                    "remaining connection slots",
                ),
            ),
            (
                "database_unavailable",
                (
                    "database system is shutting down",
                    "database system is starting up",
                    "connection refused",
                    "database unavailable",
                ),
            ),
            (
                "deadlock",
                ("deadlock detected",),
            ),
            (
                "timeout",
                ("timeout", "timed out"),
            ),
        )

        for category, patterns in categories:
            if any(pattern in message for pattern in patterns):
                parts.append(f"category={category}")
                break

    return " | ".join(parts)


def insert_log(connection, log):
    """Insere uniquement un message technique securise."""

    safe_log = dict(log)

    safe_log["message"] = sanitize_message(log)

    with connection.cursor() as cursor:
        cursor.execute(INSERT_LOG_SQL, safe_log)
        row = cursor.fetchone()

    return row[0] if row is not None else None


def collect_logs(
    connection,
    raw_logs,
    source,
    service_id=None,
    *,
    is_synthetic,
):
    """Parse et stocke un ensemble de logs."""

    result = CollectionResult()

    for raw_log in raw_logs:
        result.total += 1

        try:
            log = parse_log(
                raw_log=raw_log,
                source=source,
                service_id=service_id,
                is_synthetic=is_synthetic,
            )

        except ValueError:
            result.rejected += 1
            continue

        log_id = insert_log(connection, log)

        if log_id is None:
            result.duplicates += 1
        else:
            result.inserted += 1

    return result
