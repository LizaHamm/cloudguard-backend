
"""Collecte et stockage des logs CloudGuard."""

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


def insert_log(connection, log):
    """Insere un log et retourne son identifiant."""

    with connection.cursor() as cursor:
        cursor.execute(INSERT_LOG_SQL, log)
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
