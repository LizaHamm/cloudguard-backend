
"""Integration test for technical service mapping."""

import getpass

import psycopg

from app.ml.service_repository import resolve_targets


TARGETS = [
    {
        "source": "BACKEND",
        "selector": "app=cloudguard-backend",
        "container": "backend",
        "service_name": "CloudGuard Backend",
    },
    {
        "source": "NGINX",
        "selector": "app=cloudguard-frontend",
        "container": "frontend",
        "service_name": "CloudGuard Frontend",
    },
    {
        "source": "POSTGRESQL",
        "selector": "app=postgres",
        "container": "postgres",
        "service_name": "CloudGuard PostgreSQL",
    },
]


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

        print(
            "\n=== TEST 1: Resolve technical services ==="
        )

        resolved = resolve_targets(
            connection,
            TARGETS,
        )

        assert len(resolved) == 3

        for original, target in zip(
            TARGETS,
            resolved,
        ):
            assert target["service_id"] > 0

            assert (
                target["source"]
                == original["source"]
            )

            assert (
                target["selector"]
                == original["selector"]
            )

            assert (
                target["container"]
                == original["container"]
            )

            row = connection.execute(
                """
                SELECT name
                FROM public.service
                WHERE id = %s
                """,
                (target["service_id"],),
            ).fetchone()

            assert (
                row[0]
                == original["service_name"]
            )

            print(
                target["source"],
                "->",
                original["service_name"],
                "-> ID",
                target["service_id"],
            )

        assert len({
            target["service_id"]
            for target in resolved
        }) == 3

        print("PASS")

        print(
            "\n=== TEST 2: Unknown service rejected ==="
        )

        invalid = dict(
            TARGETS[0],
            service_name="__unknown_ml_service__",
        )

        try:
            resolve_targets(
                connection,
                [invalid],
            )

        except ValueError:
            print(
                "Unknown service correctly rejected"
            )

        else:
            raise AssertionError(
                "Unknown service was accepted"
            )

        print("PASS")

        connection.rollback()

    print("\n2/2 TESTS PASSED")
    print("ML SERVICE MAPPING INTEGRATION PASSED")


if __name__ == "__main__":
    main()
