
"""Preparation des donnees pour les modeles ML."""

import pandas as pd

from app.ml.parser import parse_log


REQUIRED_COLUMNS = {
    "timestamp",
    "source",
    "service_id",
    "raw_log",
    "scenario",
    "episode_id",
    "is_anomaly",
    "target_priority",
    "is_synthetic",
}


def preprocess_dataset(dataset):
    """Transforme les logs bruts en donnees structurees."""

    missing = REQUIRED_COLUMNS - set(dataset.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    records = []

    for row in dataset.itertuples(index=False):

        parsed = parse_log(
            raw_log=row.raw_log,
            source=row.source,
            service_id=int(row.service_id),
            is_synthetic=bool(row.is_synthetic),
        )

        parsed["scenario"] = row.scenario
        parsed["episode_id"] = row.episode_id
        parsed["is_anomaly"] = bool(row.is_anomaly)
        parsed["target_priority"] = row.target_priority

        records.append(parsed)

    processed = pd.DataFrame(records)

    if processed.empty:
        raise ValueError("Empty dataset")

    if processed["fingerprint"].duplicated().any():
        raise ValueError("Duplicate logs detected")

    processed["logged_at"] = pd.to_datetime(
        processed["logged_at"],
        utc=True,
    )

    processed = processed.sort_values(
        "logged_at"
    ).reset_index(drop=True)

    return processed
