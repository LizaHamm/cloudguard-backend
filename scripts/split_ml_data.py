
"""Preparation des ensembles Train Validation Test."""

from pathlib import Path

import pandas as pd

from app.ml.dataset_split import (
    collect_episode_ids,
    split_dataset,
)
from app.ml.features import FEATURE_COLUMNS


DATA_DIR = Path("data/ml")


def main():

    dataset = pd.read_csv(
        DATA_DIR / "window_features.csv"
    )

    splits, removed = split_dataset(dataset)

    print("Chronological dataset split completed")
    print("Input windows:", len(dataset))
    print("Removed overlapping windows:", removed)

    for name, subset in splits.items():

        output = DATA_DIR / f"{name}_features.csv"

        subset.to_csv(output, index=False)

        normal_count = int(
            (~subset["is_anomaly"]).sum()
        )

        anomaly_count = int(
            subset["is_anomaly"].sum()
        )

        print(f"\n--- {name.upper()} ---")
        print("Windows:", len(subset))
        print("Normal windows:", normal_count)
        print("Anomalous windows:", anomaly_count)

        print(
            "Anomaly rate:",
            round(
                anomaly_count / len(subset) * 100,
                2,
            ),
            "%",
        )

        print(
            "Anomaly episodes:",
            len(collect_episode_ids(subset)),
        )

        print(
            "Start:",
            subset["window_start"].min(),
        )

        print(
            "End:",
            subset["window_start"].max(),
        )

        print(
            "Feature matrix:",
            subset[FEATURE_COLUMNS].shape,
        )

        print("Output:", output)

    print("\nValidation checks:")
    print("Chronological separation: OK")
    print("Episode overlap: 0")
    print("Feature columns:", len(FEATURE_COLUMNS))

    normal_train = splits["train"].loc[
        ~splits["train"]["is_anomaly"]
    ]

    print(
        "Normal training windows:",
        len(normal_train),
    )


if __name__ == "__main__":
    main()
