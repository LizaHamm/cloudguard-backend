
"""Entrainement et comparaison des classificateurs."""

import json
from pathlib import Path
from time import perf_counter

import pandas as pd

from app.ml.priority_classifier import (
    train_models,
    evaluate_model,
    PRIORITIES,
)


DATA_DIR = Path("data/ml")


def print_metrics(metrics):

    for name in [
        "accuracy",
        "balanced_accuracy",
        "macro_precision",
        "macro_recall",
        "macro_f1",
        "weighted_f1",
        "critical_recall",
        "underestimation_rate",
        "overestimation_rate",
        "mean_priority_error",
    ]:

        value = metrics[name]

        print(
            f"{name}: {value:.4f}"
            if value is not None
            else f"{name}: N/A"
        )

    print(
        "Critical windows:",
        metrics["critical_count"],
    )

    print(
        "Critical windows underestimated:",
        metrics["critical_underestimated"],
    )

    print("\nRecall by priority:")

    for priority, recall in (
        metrics["class_recall"].items()
    ):
        print(f"{priority}: {recall:.4f}")

    print("\nConfusion matrix:")

    matrix = pd.DataFrame(
        metrics["confusion_matrix"],
        index=PRIORITIES,
        columns=PRIORITIES,
    )

    print(matrix)


def main():

    train = pd.read_csv(
        DATA_DIR / "priority_train.csv"
    )

    validation = pd.read_csv(
        DATA_DIR / "priority_validation.csv"
    )

    for dataset in [train, validation]:

        if not pd.api.types.is_bool_dtype(
            dataset["is_synthetic"]
        ):
            raise ValueError(
                "Invalid synthetic provenance"
            )

        if not dataset["is_synthetic"].all():
            raise ValueError(
                "Expected synthetic dataset"
            )

    print("CloudGuard priority classification")

    print("Training windows:", len(train))

    print(
        "Validation windows:",
        len(validation),
    )

    start = perf_counter()

    models = train_models(train)

    duration = perf_counter() - start

    print(
        f"Training duration: {duration:.2f}s"
    )

    results = {}

    comparison = []

    for name, model in models.items():

        print(f"\n--- {name.upper()} ---")

        metrics = evaluate_model(
            model,
            validation,
        )

        results[name] = metrics

        print_metrics(metrics)

        comparison.append({
            "model": name,

            "accuracy":
                metrics["accuracy"],

            "macro_f1":
                metrics["macro_f1"],

            "critical_recall":
                metrics["critical_recall"],

            "underestimation_rate":
                metrics["underestimation_rate"],

            "mean_priority_error":
                metrics["mean_priority_error"],
        })

    table = pd.DataFrame(comparison)

    table = table.sort_values(
        [
            "macro_f1",
            "critical_recall",
            "underestimation_rate",
        ],
        ascending=[False, False, True],
    )

    print("\n--- MODEL COMPARISON ---")

    print(
        table.to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}",
        )
    )

    table.to_csv(
        DATA_DIR / "priority_model_comparison.csv",
        index=False,
    )

    (
        DATA_DIR / "priority_validation_metrics.json"
    ).write_text(
        json.dumps(results, indent=2),
        encoding="utf-8",
    )

    print("\nSaved:")
    print(
        DATA_DIR / "priority_model_comparison.csv"
    )
    print(
        DATA_DIR / "priority_validation_metrics.json"
    )

    print("\nTest dataset evaluated: NO")
    print("Holdout dataset evaluated: NO")
    print("Final model selected: NO")
    print("Automatic ticket creation: DISABLED")

    print("\nModel comparison completed")


if __name__ == "__main__":
    main()
