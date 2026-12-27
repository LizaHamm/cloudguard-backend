
"""Read-only reporting for the CloudGuard ML dashboard."""

from psycopg.rows import dict_row


def get_ml_dashboard(connection):

    with connection.cursor(
        row_factory=dict_row
    ) as cursor:

        cursor.execute(
            """
            SELECT *
            FROM public.v_ml_detection_stats
            """
        )

        detection = cursor.fetchone()

        cursor.execute(
            """
            SELECT *
            FROM public.v_ml_incident_stats
            """
        )

        incidents = cursor.fetchone()

        cursor.execute(
            """
            SELECT *
            FROM public.v_ml_priority_stats
            ORDER BY CASE priority
                WHEN 'CRITICAL' THEN 1
                WHEN 'HIGH' THEN 2
                WHEN 'MEDIUM' THEN 3
                WHEN 'LOW' THEN 4
                ELSE 5
            END
            """
        )

        priorities = cursor.fetchall()

        cursor.execute(
            """
            SELECT *
            FROM public.v_ml_log_stats
            ORDER BY source, severity, is_synthetic
            """
        )

        logs = cursor.fetchall()

    return {
        "detection": detection,
        "incidents": incidents,
        "priorities": priorities,
        "logs": logs,
    }
