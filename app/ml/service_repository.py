
"""Resolve technical service IDs from PostgreSQL."""

from psycopg.rows import dict_row


def resolve_targets(connection, targets):
    resolved = []

    with connection.cursor(
        row_factory=dict_row
    ) as cursor:

        for target in targets:
            service_name = target.get("service_name")

            if (
                not isinstance(service_name, str)
                or not service_name.strip()
            ):
                raise ValueError("Invalid service name")

            cursor.execute(
                """
                SELECT id
                FROM public.service
                WHERE name = %s
                """,
                (service_name,),
            )

            row = cursor.fetchone()

            if row is None:
                raise ValueError(
                    f"Technical service not found: "
                    f"{service_name}"
                )

            resolved.append({
                "source": target["source"],
                "selector": target["selector"],
                "container": target["container"],
                "service_id": row["id"],
            })

    return resolved
