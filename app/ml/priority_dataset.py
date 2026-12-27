
"""Construction du dataset de classification des priorites."""

import pandas as pd

from app.ml.features import FEATURE_COLUMNS


PRIORITY_RANK = {
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}

RANK_PRIORITY = {
    rank: priority
    for priority, rank in PRIORITY_RANK.items()
}

WINDOW_KEYS = [
    "service_id",
    "window_start",
    "is_synthetic",
]


def build_priority_labels(logs):

    required = {
        "service_id",
        "logged_at",
        "is_synthetic",
        "is_anomaly",
        "target_priority",
    }

    missing = required - set(logs.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    data = logs.copy()

    for column in ["is_anomaly", "is_synthetic"]:

        if not pd.api.types.is_bool_dtype(data[column]):
            raise ValueError(
                f"Invalid boolean column: {column}"
            )

    data["logged_at"] = pd.to_datetime(
        data["logged_at"],
        utc=True,
    )

    if data["logged_at"].isna().any():
        raise ValueError("Missing timestamps")

    if data["service_id"].isna().any():
        raise ValueError("Missing service identifiers")

    anomalies = data.loc[
        data["is_anomaly"]
    ].copy()

    if anomalies.empty:
        raise ValueError("No anomalous logs")

    anomalies["priority_rank"] = anomalies[
        "target_priority"
    ].map(PRIORITY_RANK)

    if anomalies["priority_rank"].isna().any():
        raise ValueError(
            "Missing or invalid anomaly priorities"
        )

    anomalies["window_start"] = anomalies[
        "logged_at"
    ].dt.floor("5min")

    labels = (
        anomalies
        .groupby(WINDOW_KEYS, as_index=False)
        .agg(
            priority_rank=("priority_rank", "max"),
            anomalous_log_count=("priority_rank", "size"),
        )
    )

    labels["target_priority"] = labels[
        "priority_rank"
    ].map(RANK_PRIORITY)

    return labels


def build_priority_dataset(features, labels):

    data = features.copy()

    required = set(
        WINDOW_KEYS
        + FEATURE_COLUMNS
        + ["is_anomaly"]
    )

    missing = required - set(data.columns)

    if missing:
        raise ValueError(
            f"Missing feature columns: {sorted(missing)}"
        )

    if not pd.api.types.is_bool_dtype(
        data["is_anomaly"]
    ):
        raise ValueError("Invalid anomaly labels")

    data["window_start"] = pd.to_datetime(
        data["window_start"],
        utc=True,
    )

    anomalies = data.loc[
        data["is_anomaly"]
    ].copy()

    if anomalies.empty:
        raise ValueError("No anomalous windows")

    if anomalies[WINDOW_KEYS].duplicated().any():
        raise ValueError("Duplicate anomaly windows")

    dataset = anomalies.merge(
        labels,
        on=WINDOW_KEYS,
        how="left",
        validate="one_to_one",
    )

    if dataset["target_priority"].isna().any():
        raise ValueError(
            "Anomalous windows without priority labels"
        )

    if len(dataset) != len(anomalies):
        raise ValueError(
            "Unexpected change in window count"
        )

    return dataset.sort_values(
        ["window_start", "service_id"]
    ).reset_index(drop=True)
