
"""Extraction des features temporelles CloudGuard."""

import numpy as np
import pandas as pd


WINDOW_SIZE = "5min"

FEATURE_COLUMNS = [
    "log_count",
    "error_count",
    "error_rate",
    "warning_rate",
    "critical_count",
    "http_4xx_rate",
    "http_5xx_rate",
    "latency_mean",
    "latency_max",
    "latency_p95",
    "latency_available_rate",
    "healthcheck_count",
    "healthcheck_failure_rate",
    "postgresql_error_rate",
]


def safe_ratio(numerator, denominator):
    """Evite les divisions par zero."""

    if denominator == 0:
        return 0.0

    return float(numerator / denominator)


def aggregate_window(group):
    """Calcule les indicateurs d'une fenetre."""

    count = len(group)

    errors = group["severity"].isin(
        ["ERROR", "CRITICAL"]
    )

    warnings = group["severity"].eq("WARNING")
    critical = group["severity"].eq("CRITICAL")

    http = group["http_status"]

    http_4xx = http.between(400, 499)
    http_5xx = http.between(500, 599)

    http_count = http.notna().sum()

    latency = group["response_time_ms"].dropna()

    healthchecks = group["is_healthcheck"]

    healthcheck_failures = (
        healthchecks
        & (errors | http.ge(400))
    )

    postgres = group["source"].eq("POSTGRESQL")

    postgres_errors = postgres & errors

    return {
        "log_count": count,
        "error_count": int(errors.sum()),
        "error_rate": safe_ratio(errors.sum(), count),
        "warning_rate": safe_ratio(warnings.sum(), count),
        "critical_count": int(critical.sum()),
        "http_4xx_rate": safe_ratio(
            http_4xx.sum(), http_count
        ),
        "http_5xx_rate": safe_ratio(
            http_5xx.sum(), http_count
        ),
        "latency_mean": (
            float(latency.mean())
            if len(latency) else 0.0
        ),
        "latency_max": (
            float(latency.max())
            if len(latency) else 0.0
        ),
        "latency_p95": (
            float(latency.quantile(0.95))
            if len(latency) else 0.0
        ),
        "latency_available_rate": safe_ratio(
            len(latency), count
        ),
        "healthcheck_count": int(healthchecks.sum()),
        "healthcheck_failure_rate": safe_ratio(
            healthcheck_failures.sum(),
            healthchecks.sum(),
        ),
        "postgresql_error_rate": safe_ratio(
            postgres_errors.sum(),
            postgres.sum(),
        ),
    }


def build_features(logs, include_labels=False):
    """Construit les features par service et fenetre."""

    data = logs.copy()

    if data.empty:
        raise ValueError("Empty log dataset")

    data["logged_at"] = pd.to_datetime(
        data["logged_at"],
        utc=True,
    )

    if data["service_id"].isna().any():
        raise ValueError("Missing service identifier")

    if data["logged_at"].isna().any():
        raise ValueError("Missing timestamp")

    for column in ["is_healthcheck", "is_synthetic"]:
        if not pd.api.types.is_bool_dtype(data[column]):
            raise ValueError(f"Invalid boolean: {column}")

    data["window_start"] = (
        data["logged_at"].dt.floor(WINDOW_SIZE)
    )

    records = []

    grouped = data.groupby(
        [
            "service_id",
            "window_start",
            "is_synthetic",
        ],
        sort=True,
    )

    for (service_id, start, synthetic), group in grouped:

        record = {
            "service_id": service_id,
            "window_start": start,
            "window_end": (
                start + pd.Timedelta(WINDOW_SIZE)
            ),
            "is_synthetic": synthetic,
        }

        record.update(aggregate_window(group))

        if include_labels:
            record["is_anomaly"] = bool(
                group["is_anomaly"].any()
            )

            episodes = group.loc[
                group["is_anomaly"],
                "episode_id",
            ]

            record["anomaly_episode_ids"] = "|".join(
                sorted(set(episodes.dropna()))
            )

        records.append(record)

    features = pd.DataFrame(records)

    features = features.sort_values(
        ["window_start", "service_id", "is_synthetic"]
    ).reset_index(drop=True)

    values = features[FEATURE_COLUMNS].to_numpy(
        dtype=float
    )

    if not np.isfinite(values).all():
        raise ValueError("Non-finite feature values")

    return features
