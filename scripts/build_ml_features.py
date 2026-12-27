
"""Generation de la matrice de features ML."""

from pathlib import Path

import pandas as pd

from app.ml.features import (
    FEATURE_COLUMNS,
    build_features,
)


INPUT = Path("data/ml/processed_logs.csv")
OUTPUT = Path("data/ml/window_features.csv")


def main():

    logs = pd.read_csv(INPUT)

    features = build_features(
        logs,
        include_labels=True,
    )

    assert features["log_count"].sum() == len(logs)
    assert features["is_synthetic"].all()

    assert not features[
        FEATURE_COLUMNS
    ].isna().any().any()

    assert not features.duplicated(
        subset=[
            "service_id",
            "window_start",
            "is_synthetic",
        ]
    ).any()

    features.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8",
    )

    print("Feature engineering completed")

    print("\nInput logs:", len(logs))
    print("Total windows:", len(features))
    print("Total aggregated logs:", features["log_count"].sum())
    print("Window duration: 5 minutes")
    print("Number of ML features:", len(FEATURE_COLUMNS))

    print("\nWindow labels:")
    print(features["is_anomaly"].value_counts())

    print("\nWindows per service:")
    print(features["service_id"].value_counts())

    print("\nFeature statistics:")
    print(
        features[FEATURE_COLUMNS]
        .describe()
        .round(3)
        .T
        .to_string()
    )

    print("\nMissing feature values:")
    print(features[FEATURE_COLUMNS].isna().sum().sum())

    print("\nFeature matrix shape:")
    print(features[FEATURE_COLUMNS].shape)

    print("\nOutput:", OUTPUT)


if __name__ == "__main__":
    main()
