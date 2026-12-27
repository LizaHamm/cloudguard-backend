
"""Preparation du dataset synthetique CloudGuard."""

from pathlib import Path

import pandas as pd

from app.ml.preprocessing import preprocess_dataset


INPUT = Path("data/ml/synthetic_logs.csv")
OUTPUT = Path("data/ml/processed_logs.csv")


def main():

    dataset = pd.read_csv(INPUT)

    for column in ["is_anomaly", "is_synthetic"]:
        if not pd.api.types.is_bool_dtype(dataset[column]):
            raise ValueError(
                f"Invalid boolean column: {column}"
            )

    processed = preprocess_dataset(dataset)

    assert len(processed) == len(dataset)
    assert processed["fingerprint"].is_unique
    assert processed["is_synthetic"].all()
    assert processed["logged_at"].is_monotonic_increasing

    processed.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8",
    )

    print("Preprocessing completed")
    print("Input logs:", len(dataset))
    print("Processed logs:", len(processed))

    print(
        "Duplicate fingerprints:",
        processed["fingerprint"].duplicated().sum(),
    )

    print("\nSeverity distribution:")
    print(processed["severity"].value_counts())

    print("\nHTTP status distribution:")
    print(
        processed["http_status"]
        .value_counts(dropna=False)
    )

    print("\nMissing values:")
    print(processed.isna().sum())

    print("\nHealthchecks:")
    print(processed["is_healthcheck"].value_counts())

    print("\nOutput:", OUTPUT)
    print("Dataset shape:", processed.shape)


if __name__ == "__main__":
    main()
