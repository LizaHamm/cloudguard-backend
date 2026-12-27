
"""Comparaison des seuils sur le jeu de validation."""

import json
from pathlib import Path

import joblib
import pandas as pd

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from app.ml.anomaly_detector import anomaly_scores

from app.ml.threshold_optimizer import (
    build_threshold_table,
    select_strategies,
    evaluate_threshold,
)


DATA_DIR = Path("data/ml")
MODEL_DIR = Path("models")
FIGURE_DIR = DATA_DIR / "figures"


def main():

    validation = pd.read_csv(
        DATA_DIR / "validation_features.csv"
    )

    if not pd.api.types.is_bool_dtype(
        validation["is_anomaly"]
    ):
        raise ValueError("Invalid anomaly labels")

    model = joblib.load(
        MODEL_DIR / "isolation_forest.joblib"
    )

    metadata = json.loads(
        (MODEL_DIR / "anomaly_metadata.json")
        .read_text(encoding="utf-8")
    )

    labels = validation["is_anomaly"].to_numpy()

    scores = anomaly_scores(
        model,
        validation,
    )

    table = build_threshold_table(
        labels,
        scores,
    )

    strategies = select_strategies(table)

    strategies["baseline_v1"] = evaluate_threshold(
        labels,
        scores,
        metadata["threshold"],
    )

    strategies["sklearn_default"] = evaluate_threshold(
        labels,
        scores,
        -float(model.offset_),
    )

    comparison = pd.DataFrame([
        {"strategy": name, **result}
        for name, result in strategies.items()
        if result is not None
    ])

    columns = [
        "strategy",
        "threshold",
        "precision",
        "recall",
        "f1",
        "f2",
        "false_positive_rate",
        "fp",
        "fn",
        "tp",
    ]

    print("CloudGuard threshold optimization")
    print("Dataset: VALIDATION ONLY")
    print("Validation windows:", len(validation))
    print("Thresholds evaluated:", len(table))

    print("\nStrategy comparison:")

    print(
        comparison[columns]
        .round(4)
        .to_string(index=False)
    )

    table.to_csv(
        DATA_DIR / "threshold_search.csv",
        index=False,
    )

    comparison.to_csv(
        DATA_DIR / "threshold_comparison.csv",
        index=False,
    )

    FIGURE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    fig, ax = plt.subplots(figsize=(11, 6))

    ax.plot(
        table["threshold"],
        table["precision"],
        label="Precision",
    )

    ax.plot(
        table["threshold"],
        table["recall"],
        label="Recall",
    )

    ax.plot(
        table["threshold"],
        table["f1"],
        label="F1-score",
    )

    ax.plot(
        table["threshold"],
        table["f2"],
        label="F2-score",
    )

    ax.plot(
        table["threshold"],
        table["false_positive_rate"],
        label="False positive rate",
        linestyle=":",
    )

    ax.axvline(
        metadata["threshold"],
        linestyle="--",
        label="Baseline V1",
    )

    ax.set_xlabel("Anomaly threshold")
    ax.set_ylabel("Metric value")

    ax.set_title(
        "CloudGuard - Threshold optimization"
        " (validation)"
    )

    ax.legend()
    ax.grid(alpha=0.25)

    fig.tight_layout()

    fig.savefig(
        FIGURE_DIR / "06_threshold_optimization.png",
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    print("\nSaved:")
    print(DATA_DIR / "threshold_search.csv")
    print(DATA_DIR / "threshold_comparison.csv")
    print(FIGURE_DIR / "06_threshold_optimization.png")

    print("\nOriginal model preserved: YES")
    print("Original threshold preserved: YES")
    print("Test dataset used: NO")
    print("Threshold optimization completed")


if __name__ == "__main__":
    main()
