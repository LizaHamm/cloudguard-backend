
"""Evaluation independante de la politique CloudGuard."""

import json
from pathlib import Path

import joblib
import pandas as pd

from app.ml.anomaly_detector import (
    anomaly_scores,
    evaluate_detector,
)

from app.ml.detection_policy import classify_scores


DATA_DIR = Path("data/ml")
MODEL_DIR = Path("models")


def main():

    dataset = pd.read_csv(
        DATA_DIR / "holdout_features.csv"
    )

    metadata = json.loads(
        (MODEL_DIR / "anomaly_metadata.json")
        .read_text(encoding="utf-8")
    )

    policy = json.loads(
        (MODEL_DIR / "detection_policy_v2.json")
        .read_text(encoding="utf-8")
    )

    assert policy["model_version"] == metadata["model_version"]
    assert policy["model_name"] == metadata["model_name"]

    assert (
        policy["anomaly_threshold"]
        == metadata["threshold"]
    )

    assert not policy[
        "automatic_ticket_creation_enabled"
    ]

    assert pd.api.types.is_bool_dtype(
        dataset["is_anomaly"]
    )

    assert pd.api.types.is_bool_dtype(
        dataset["is_synthetic"]
    )

    assert dataset["is_synthetic"].all()

    model = joblib.load(
        MODEL_DIR / "isolation_forest.joblib"
    )

    low = policy["suspicion_threshold"]
    high = policy["anomaly_threshold"]

    scores = anomaly_scores(model, dataset)

    decisions = classify_scores(
        scores,
        low,
        high,
    )

    results = dataset[
        [
            "service_id",
            "window_start",
            "window_end",
            "is_anomaly",
            "anomaly_episode_ids",
            "is_synthetic",
        ]
    ].copy()

    results["anomaly_score"] = scores
    results["decision"] = decisions

    metrics = {
        "surveillance_v2": evaluate_detector(
            model,
            dataset,
            low,
        ),
        "anomaly_v1": evaluate_detector(
            model,
            dataset,
            high,
        ),
    }

    print("CloudGuard independent evaluation")
    print("Model:", metadata["model_name"])
    print("Model version:", metadata["model_version"])
    print("Policy version:", policy["policy_version"])

    print("\nWindows:", len(dataset))
    print("Suspicion threshold:", low)
    print("Anomaly threshold:", high)

    print("\n--- DECISION DISTRIBUTION ---")

    print(results["decision"].value_counts())

    print("\n--- REAL CLASS / DECISION ---")

    matrix = pd.crosstab(
        results["is_anomaly"],
        results["decision"],
    ).reindex(
        index=[False, True],
        columns=["NORMAL", "SUSPECT", "ANOMALY"],
        fill_value=0,
    )

    print(matrix)

    for name, values in metrics.items():

        print(f"\n--- {name.upper()} ---")

        for key, value in values.items():

            if isinstance(value, float):
                print(f"{key}: {value:.4f}")
            else:
                print(f"{key}: {value}")

    results.to_csv(
        DATA_DIR / "holdout_predictions.csv",
        index=False,
    )

    (DATA_DIR / "holdout_metrics.json").write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    print("\nSaved:")
    print(DATA_DIR / "holdout_predictions.csv")
    print(DATA_DIR / "holdout_metrics.json")

    print("\nModel retrained: NO")
    print("Thresholds modified: NO")
    print("Automatic ticket creation: DISABLED")
    print("Independent evaluation completed")


if __name__ == "__main__":
    main()
