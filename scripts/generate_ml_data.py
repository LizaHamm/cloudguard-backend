
"""Generation reproductible des logs synthetiques CloudGuard."""

import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd


SEED = 42

OUTPUT = Path("data/ml/synthetic_logs.csv")

START = datetime(
    2026, 12, 1, tzinfo=timezone.utc
)

SCENARIOS = [
    ("normal", 5500, False, None),
    ("healthcheck", 3000, False, None),
    ("http_404", 300, True, "LOW"),
    ("high_latency", 400, True, "MEDIUM"),
    ("http_500", 300, True, "HIGH"),
    ("db_saturation", 200, True, "HIGH"),
    ("http_503", 200, True, "CRITICAL"),
    ("db_unavailable", 100, True, "CRITICAL"),
]

SERVICES = {
    1: "Paiement",
    2: "Reservation",
    3: "Logistique",
}

ENDPOINTS = {
    1: "/api/payments",
    2: "/api/reservations",
    3: "/api/tracking",
}


def generate_message(scenario, service_id, rng):

    endpoint = ENDPOINTS[service_id]

    if scenario == "normal":
        source = rng.choice(["BACKEND", "NGINX"])
        status = rng.choice([200, 201, 204])
        latency = rng.randint(20, 350)

        message = (
            f'INFO: "GET {endpoint} HTTP/1.1" '
            f'{status} response_time_ms={latency}'
        )

    elif scenario == "healthcheck":
        source = rng.choice(["BACKEND", "NGINX"])
        latency = rng.randint(2, 30)

        message = (
            'INFO: "GET /health HTTP/1.1" '
            f'200 response_time_ms={latency}'
        )

    elif scenario == "http_404":
        source = rng.choice(["BACKEND", "NGINX"])

        message = (
            f'WARNING: "GET {endpoint}/unknown '
            'HTTP/1.1" 404 '
            f'response_time_ms={rng.randint(20, 200)}'
        )

    elif scenario == "high_latency":
        source = "BACKEND"

        message = (
            f'WARNING: "GET {endpoint} HTTP/1.1" '
            f'200 response_time_ms={rng.randint(1500, 8000)}'
        )

    elif scenario == "http_500":
        source = "BACKEND"

        error = rng.choice([
            "internal server error",
            "unexpected application exception",
            "transaction processing failed",
        ])

        message = (
            f'ERROR: "POST {endpoint} HTTP/1.1" '
            f'500 response_time_ms={rng.randint(100, 3000)} '
            f'{error}'
        )

    elif scenario == "db_saturation":
        source = "POSTGRESQL"

        message = rng.choice([
            "ERROR: connection pool exhausted",
            "ERROR: too many database connections",
            "WARNING: database connection timeout",
        ])

    elif scenario == "http_503":
        source = rng.choice(["BACKEND", "NGINX"])

        message = (
            f'ERROR: "GET {endpoint} HTTP/1.1" '
            f'503 response_time_ms={rng.randint(1000, 10000)} '
            'service unavailable'
        )

    elif scenario == "db_unavailable":
        source = "POSTGRESQL"

        message = rng.choice([
            "FATAL: database connection refused",
            "FATAL: database system unavailable",
            "PANIC: could not access database files",
        ])

    else:
        raise ValueError(f"Unknown scenario: {scenario}")

    return source, message


def generate_dataset():

    rng = random.Random(SEED)

    events = []

    for scenario, count, anomaly, priority in SCENARIOS:

        remaining = count

        while remaining > 0:

            # Les anomalies sont regroupees en episodes.
            episode_size = (
                min(remaining, rng.randint(5, 25))
                if anomaly
                else 1
            )

            episode_id = f"episode-{len(events):06d}"

            service_id = rng.choice(
                list(SERVICES)
            )

            start_offset = rng.randint(
                0, 7 * 24 * 3600 - 300
            )

            for index in range(episode_size):

                timestamp = START + timedelta(
                    seconds=start_offset + index * 3,
                    microseconds=rng.randint(0, 999999),
                )

                source, message = generate_message(
                    scenario,
                    service_id,
                    rng,
                )

                timestamp_text = (
                    timestamp.isoformat()
                    .replace("+00:00", "Z")
                )

                events.append({
                    "timestamp": timestamp_text,
                    "source": source,
                    "service_id": service_id,
                    "service_name": SERVICES[service_id],
                    "raw_log": f"{timestamp_text} {message}",
                    "scenario": scenario,
                    "episode_id": episode_id,
                    "is_anomaly": anomaly,
                    "target_priority": priority,
                    "is_synthetic": True,
                })

            remaining -= episode_size

    dataset = pd.DataFrame(events)

    dataset = dataset.sort_values(
        "timestamp"
    ).reset_index(drop=True)

    return dataset


def main():

    dataset = generate_dataset()

    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    assert len(dataset) == 10000
    assert dataset["raw_log"].is_unique
    assert dataset["is_synthetic"].all()

    dataset.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8",
    )

    print("Dataset generated:", OUTPUT)
    print("Total logs:", len(dataset))

    print("\nAnomaly distribution:")
    print(dataset["is_anomaly"].value_counts())

    print("\nScenario distribution:")
    print(dataset["scenario"].value_counts())

    print("\nPriority distribution:")
    print(
        dataset["target_priority"]
        .value_counts(dropna=False)
    )

    print("\nSource distribution:")
    print(dataset["source"].value_counts())

    print("\nDataset size:")
    print(round(OUTPUT.stat().st_size / 1024, 2), "KB")


if __name__ == "__main__":
    main()
