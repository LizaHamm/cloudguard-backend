
"""Read-only local PostgreSQL integration test."""

import getpass

import psycopg

from app.ml.technician_repository import (
    load_technician_profiles,
    recommend_for_service,
)


def main():

    password = getpass.getpass(
        "Local cloudguard_ml password: "
    )

    with psycopg.connect(
        host="127.0.0.1",
        port=15433,
        dbname="cloudguard",
        user="cloudguard_ml",
        password=password,
        connect_timeout=5,
    ) as connection:

        connection.execute(
            "SET TRANSACTION READ ONLY"
        )

        services = connection.execute(
            """
            SELECT id, name
            FROM public.service
            ORDER BY id
            """
        ).fetchall()

        assert services, "No services available"

        print("PostgreSQL connection: OK")
        print("Transaction: READ ONLY")

        for service_id, service_name in services:

            profiles = load_technician_profiles(
                connection,
                service_id,
            )

            print(f"\n--- {service_name} ---")
            print("Technicians:", len(profiles))

            for profile in profiles:

                print(
                    f"{profile.technician_name} "
                    f"| skill={profile.skill_level} "
                    f"| total={profile.total_tickets} "
                    f"| resolved={profile.resolved_tickets} "
                    f"| active={profile.active_tickets} "
                    f"| service experience="
                    f"{profile.service_resolved_tickets}"
                )

            for priority in ["HIGH", "CRITICAL"]:

                result = recommend_for_service(
                    connection,
                    service_id,
                    priority,
                )

                if result is None:

                    print(
                        f"{priority}: MANUAL ASSIGNMENT"
                    )

                else:

                    print(
                        f"{priority}: "
                        f"{result.technician_name} "
                        f"| score={result.score:.4f}"
                    )

        connection.rollback()

    print("\nDatabase modified: NO")
    print("PostgreSQL integration completed")


if __name__ == "__main__":
    main()
