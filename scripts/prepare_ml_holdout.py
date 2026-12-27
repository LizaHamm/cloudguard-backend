
"""Preparation du dataset independant CloudGuard."""

from pathlib import Path

import pandas as pd

from app.ml.preprocessing import preprocess_dataset
from app.ml.features import (
    build_features,
    FEATURE_COLUMNS,
)


DATA_DIR = Path("data/ml")


def main():

    raw = pd.read_csv(
        DATA_DIR / "holdout_logs.csv"
    )

    initial = pd.read_csv(
        DATA_DIR / "processed_logs.csv"
    )

    for column in ["is_anomaly", "is_synthetic"]:

        if not pd.api.types.is_bool_dtype(raw[column]):
            raise ValueError(f"Invalid labels: {column}")

    processed = preprocess_dataset(raw)

    assert len(processed) == len(raw)
    assert processed["is_synthetic"].all()
    assert processed["fingerprint"].is_unique

    initial_fingerprints = set(initial["fingerprint"])

    holdout_fingerprints = set(
        processed["fingerprint"]
    )

    overlap = (
        initial_fingerprints
        & holdout_fingerprints
    )

    assert not overlap, "Overlapping logs detected"

    initial_end = pd.to_datetime(
        initial["logged_at"],
        utc=True,
    ).max()

    holdout_start = pd.to_datetime(
        processed["logged_at"],
        utc=True,
    ).min()

    assert holdout_start > initial_end

    features = build_features(
        processed,
        include_labels=True,
    )

    assert features["log_count"].sum() == len(raw)
    assert features["is_anomaly"].nunique() == 2

    assert not features[
        FEATURE_COLUMNS
    ].isna().any().any()

    processed.to_csv(
        DATA_DIR / "holdout_processed_logs.csv",
        index=False,
    )

    features.to_csv(
        DATA_DIR / "holdout_features.csv",
        index=False,
    )

    print("Independent dataset preparation completed")

    print("\nInput logs:", len(raw))
    print("Processed logs:", len(processed))
    print("Total windows:", len(features))

    print(
        "Normal windows:",
        int((~features["is_anomaly"]).sum()),
    )

    print(
        "Anomalous windows:",
        int(features["is_anomaly"].sum()),
    )

    print(
        "Feature matrix:",
        features[FEATURE_COLUMNS].shape,
    )

    print("\nIndependence checks:")
    print("Overlapping fingerprints:", len(overlap))
    print("Initial dataset end:", initial_end)
    print("Holdout dataset start:", holdout_start)
    print("Chronological independence: OK")
    print("Synthetic data only: YES")

    print("\nSaved:")
    print(DATA_DIR / "holdout_processed_logs.csv")
    print(DATA_DIR / "holdout_features.csv")


if __name__ == "__main__":
    main()
