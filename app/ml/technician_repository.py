
"""Read technician profiles from CloudGuard PostgreSQL."""

from psycopg.rows import dict_row

from app.ml.technician_recommender import (
    TechnicianProfile,
    recommend_technician,
)


TECHNICIAN_PROFILES_SQL = """
SELECT
    t.technician_id,
    t.technician_name,
    s.skill_level,
    t.total_tickets,
    t.resolved_tickets,
    t.active_tickets,
    t.critical_active_tickets,
    COALESCE(s.resolved_tickets, 0)
        AS service_resolved_tickets,
    t.avg_resolution_hours
FROM public.v_technician_stats AS t
JOIN public.v_technician_service_stats AS s
    ON s.technician_id = t.technician_id
WHERE s.service_id = %s
ORDER BY t.technician_id
"""


def load_technician_profiles(connection, service_id):

    if (
        isinstance(service_id, bool)
        or not isinstance(service_id, int)
        or service_id <= 0
    ):
        raise ValueError("Invalid service ID")

    with connection.cursor(
        row_factory=dict_row
    ) as cursor:

        cursor.execute(
            TECHNICIAN_PROFILES_SQL,
            (service_id,),
        )

        rows = cursor.fetchall()

    return [
        TechnicianProfile(
            technician_id=int(row["technician_id"]),
            technician_name=row["technician_name"],
            skill_level=(
                int(row["skill_level"])
                if row["skill_level"] is not None
                else None
            ),
            total_tickets=int(row["total_tickets"]),
            resolved_tickets=int(row["resolved_tickets"]),
            active_tickets=int(row["active_tickets"]),
            critical_active_tickets=int(
                row["critical_active_tickets"]
            ),
            service_resolved_tickets=int(
                row["service_resolved_tickets"]
            ),
            avg_resolution_hours=(
                float(row["avg_resolution_hours"])
                if row["avg_resolution_hours"] is not None
                else None
            ),
        )
        for row in rows
    ]


def recommend_for_service(
    connection,
    service_id,
    priority,
):

    profiles = load_technician_profiles(
        connection,
        service_id,
    )

    return recommend_technician(
        profiles,
        priority,
    )
