
"""Preparation des datasets de classification CloudGuard."""

from pathlib import Path

import pandas as pd

from app.ml.features import FEATURE_COLUMNS

from app.ml.priority_dataset import (
    PRIORITY_RANK,
    build_priority_labels,
    build_priority_dataset,
)


DATA_DIR = Path("data/ml")


def prepare_split(name, feature_file, labels):

    features = pd.read_csv(
        DATA_DIR / feature_file
    )

    dataset = build_priority_dataset(
        features,
        labels,
    )

    output = DATA_DIR / f"priority_{name}.csv"

    dataset.to_csv(
        output,
        index=False,
    )

    distribution = dataset[
        "target_priority"
    ].value_counts().reindex(
        list(PRIORITY_RANK),
        fill_value=0,
    )

    print(f"\n--- {name.upper()} ---")

    print("Anomalous windows:", len(dataset))

    print(
        "Feature matrix:",
        dataset[FEATURE_COLUMNS].shape,
    )

    print("\nPriority distribution:")
    print(distribution)

    missing_classes = distribution[
        distribution == 0
    ].index.tolist()

    print(
        "Missing classes:",
        missing_classes or "NONE",
    )

    print(
        "Start:",
        dataset["window_start"].min(),
    )

    print(
        "End:",
        dataset["window_start"].max(),
    )

    print("Saved:", output)

    return dataset


def main():

    initial_logs = pd.read_csv(
        DATA_DIR / "processed_logs.csv"
    )

    holdout_logs = pd.read_csv(
        DATA_DIR / "holdout_processed_logs.csv"
    )

    initial_labels = build_priority_labels(
        initial_logs
    )

    holdout_labels = build_priority_labels(
        holdout_logs
    )

    train = prepare_split(
        "train",
        "train_features.csv",
        initial_labels,
    )

    validation = prepare_split(
        "validation",
        "validation_features.csv",
        initial_labels,
    )

    test = prepare_split(
        "test",
        "test_features.csv",
        initial_labels,
    )

    holdout = prepare_split(
        "holdout",
        "holdout_features.csv",
        holdout_labels,
    )

    assert (
        train["window_start"].max()
        < validation["window_start"].min()
    )

    assert (
        validation["window_start"].max()
        < test["window_start"].min()
    )

    assert (
        test["window_start"].max()
        < holdout["window_start"].min()
    )

    assert (
        len(train)
        + len(validation)
        + len(test)
        == len(initial_labels)
    )

    assert len(holdout) == len(holdout_labels)

    print("\n--- DATASET SUMMARY ---")

    print("Train:", len(train))
    print("Validation:", len(validation))
    print("Test:", len(test))
    print("Independent holdout:", len(holdout))

    print(
        "Total priority windows:",
        len(train)
        + len(validation)
        + len(test)
        + len(holdout),
    )

    print("Chronological separation: OK")
    print("Priority aggregation: MAXIMUM")
    print("Original datasets preserved: YES")

    print(
        "Priority labels included in model features:",
        "target_priority" in FEATURE_COLUMNS,
    )

    print("\nPriority dataset preparation completed")


if __name__ == "__main__":
    main()
