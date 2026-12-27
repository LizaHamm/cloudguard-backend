
"""Validate ML API against local PostgreSQL."""

import getpass
import os
import secrets

from psycopg.conninfo import make_conninfo


def main():

    db_password = getpass.getpass(
        "Local cloudguard_app password: "
    )

    os.environ["DATABASE_URL"] = make_conninfo(
        host="127.0.0.1",
        port=15433,
        dbname="cloudguard",
        user="cloudguard_app",
        password=db_password,
    )

    os.environ["JWT_SECRET"] = secrets.token_hex(32)
    os.environ["APP_PHASE"] = "2"
    os.environ["FRONTEND_DIR"] = ""

    from fastapi.testclient import TestClient
    from app.main import app
    from app.db import connect
    from app.security import issue_token

    endpoints = [
        "/api/ml/stats",
        "/api/ml/predictions",
        "/api/ml/incidents",
        "/api/ml/technicians",
    ]

    with connect() as connection:

        connection.execute(
            "SET TRANSACTION READ ONLY"
        )

        users = connection.execute(
            """
            SELECT id, role
            FROM public.app_user
            WHERE role IN (
                'ADMIN',
                'SUPERVISOR',
                'TECHNICIAN',
                'SERVICE'
            )
            ORDER BY id
            """
        ).fetchall()

        identities = {}

        for user in users:
            identities.setdefault(
                user["role"],
                user["id"],
            )

        connection.rollback()

    assert {
        "ADMIN",
        "SUPERVISOR",
        "TECHNICIAN",
        "SERVICE",
    }.issubset(identities)

    print("PostgreSQL connection: OK")
    print("Database role: cloudguard_app")

    with TestClient(app) as client:

        response = client.get("/health")
        assert response.status_code == 200

        print("API health: OK")

        print("\n--- WITHOUT AUTHENTICATION ---")

        for endpoint in endpoints:

            response = client.get(endpoint)

            assert response.status_code == 401

            print(endpoint, response.status_code)

        for role, user_id in identities.items():

            print(f"\n--- {role} ---")

            headers = {
                "Authorization": (
                    f"Bearer {issue_token(user_id)}"
                )
            }

            for endpoint in endpoints:

                response = client.get(
                    endpoint,
                    headers=headers,
                )

                if role == "SERVICE":
                    expected = 401

                elif role == "TECHNICIAN":
                    expected = (
                        200
                        if endpoint == "/api/ml/incidents"
                        else 403
                    )

                else:
                    expected = 200

                assert response.status_code == expected, (
                    endpoint,
                    role,
                    response.status_code,
                    response.text,
                )

                print(
                    endpoint,
                    response.status_code,
                    "OK",
                )

                if (
                    role == "ADMIN"
                    and endpoint == "/api/ml/stats"
                ):
                    dashboard = response.json()

                    assert set(dashboard) == {
                        "detection",
                        "incidents",
                        "priorities",
                        "logs",
                    }

                    print(
                        "Total predictions:",
                        dashboard["detection"][
                            "total_predictions"
                        ],
                    )

                    print(
                        "Total ML incidents:",
                        dashboard["incidents"][
                            "total_ml_incidents"
                        ],
                    )

                if (
                    role == "ADMIN"
                    and endpoint == "/api/ml/technicians"
                ):
                    technicians = response.json()

                    assert technicians

                    print(
                        "Technicians:",
                        len(technicians),
                    )

        print("\n--- FILTER VALIDATION ---")

        headers = {
            "Authorization": (
                f"Bearer {issue_token(identities['ADMIN'])}"
            )
        }

        response = client.get(
            "/api/ml/predictions",
            params={
                "anomalies_only": True,
                "priority": "HIGH",
                "limit": 10,
            },
            headers=headers,
        )

        assert response.status_code == 200

        print("Prediction filters: OK")

        response = client.get(
            "/api/ml/technicians",
            params={"service_id": 3},
            headers=headers,
        )

        assert response.status_code == 200

        print("Service technician statistics: OK")

    print("\nDatabase modified: NO")
    print("ML API DATABASE INTEGRATION PASSED")


if __name__ == "__main__":
    main()
