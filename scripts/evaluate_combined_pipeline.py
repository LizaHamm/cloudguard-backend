
"""Evaluate the complete CloudGuard ML pipeline."""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.ml.features import FEATURE_COLUMNS
from app.ml.anomaly_detector import anomaly_scores
from app.ml.detection_policy import classify_scores
from app.ml.priority_dataset import PRIORITY_RANK

from app.ml.decision_engine import (
    decide_action,
    TICKET_CANDIDATE,
    DEFAULT_CONFIDENCE_THRESHOLD,
)


DATA_DIR = Path("data/ml")
MODEL_DIR = Path("models")

CONFIDENCE_THRESHOLD = DEFAULT_CONFIDENCE_THRESHOLD

KEYS = [
    "service_id",
    "window_start",
    "is_synthetic",
]


def main():

    features = pd.read_csv(
        DATA_DIR / "holdout_features.csv"
    )

    priorities = pd.read_csv(
        DATA_DIR / "priority_holdout.csv"
    )

    assert features["is_synthetic"].all()
    assert priorities["is_synthetic"].all()

    dataset = features.merge(
        priorities[KEYS + ["target_priority"]],
        on=KEYS,
        how="left",
        validate="one_to_one",
    )

    assert len(dataset) == len(features)

    assert (
        dataset["target_priority"].notna()
        == dataset["is_anomaly"]
    ).all()

    dataset["actual_priority"] = (
        dataset["target_priority"].fillna("NORMAL")
    )

    detector = joblib.load(
        MODEL_DIR / "isolation_forest.joblib"
    )

    classifier = joblib.load(
        MODEL_DIR / "priority_classifier.joblib"
    )

    policy = json.loads(
        (
            MODEL_DIR / "detection_policy_v2.json"
        ).read_text(encoding="utf-8")
    )

    priority_metadata = json.loads(
        (
            MODEL_DIR / "priority_metadata.json"
        ).read_text(encoding="utf-8")
    )

    assert (
        priority_metadata["feature_columns"]
        == FEATURE_COLUMNS
    )

    assert not policy[
        "automatic_ticket_creation_enabled"
    ]

    assert not priority_metadata[
        "automatic_ticket_creation_enabled"
    ]

    dataset["anomaly_score"] = anomaly_scores(
        detector,
        dataset,
    )

    dataset["decision"] = classify_scores(
        dataset["anomaly_score"].to_numpy(),
        policy["suspicion_threshold"],
        policy["anomaly_threshold"],
    )

    flagged = dataset["decision"] != "NORMAL"

    dataset["predicted_priority"] = "NORMAL"
    dataset["confidence"] = np.nan

    if flagged.any():

        matrix = dataset.loc[
            flagged,
            FEATURE_COLUMNS,
        ].to_numpy(dtype=float)

        predictions = classifier.predict(matrix)

        probabilities = classifier.predict_proba(
            matrix
        )

        dataset.loc[
            flagged,
            "predicted_priority",
        ] = predictions

        dataset.loc[
            flagged,
            "confidence",
        ] = probabilities.max(axis=1)

    # Centralized decision engine.
    dataset["action"] = [
        decide_action(
            detection=row.decision,
            predicted_priority=row.predicted_priority,
            confidence=(
                None
                if pd.isna(row.confidence)
                else float(row.confidence)
            ),
            confidence_threshold=CONFIDENCE_THRESHOLD,
        )
        for row in dataset.itertuples(index=False)
    ]

    candidate = (
        dataset["action"] == TICKET_CANDIDATE
    )

    actual_anomaly = dataset["is_anomaly"]

    correct_priority = (
        dataset["actual_priority"]
        == dataset["predicted_priority"]
    )

    actual_critical = (
        dataset["actual_priority"] == "CRITICAL"
    )

    critical_detected = (
        actual_critical & flagged
    )

    critical_classified = (
        actual_critical
        & flagged
        & correct_priority
    )

    order = ["NORMAL"] + list(PRIORITY_RANK)

    confusion = pd.crosstab(
        dataset["actual_priority"],
        dataset["predicted_priority"],
    ).reindex(
        index=order,
        columns=order,
        fill_value=0,
    )

    metrics = {
        "total_windows": int(len(dataset)),
        "actual_anomalies": int(
            actual_anomaly.sum()
        ),
        "detected_anomalies": int(
            (actual_anomaly & flagged).sum()
        ),
        "missed_anomalies": int(
            (actual_anomaly & ~flagged).sum()
        ),
        "false_alerts": int(
            (~actual_anomaly & flagged).sum()
        ),
        "correct_anomaly_priorities": int(
            (
                actual_anomaly
                & flagged
                & correct_priority
            ).sum()
        ),
        "end_to_end_priority_recall": float(
            (
                actual_anomaly
                & flagged
                & correct_priority
            ).sum()
            / max(int(actual_anomaly.sum()), 1)
        ),
        "actual_critical_windows": int(
            actual_critical.sum()
        ),
        "detected_critical_windows": int(
            critical_detected.sum()
        ),
        "correctly_classified_critical_windows": int(
            critical_classified.sum()
        ),
        "missed_critical_windows": int(
            (actual_critical & ~flagged).sum()
        ),
        "end_to_end_critical_recall": float(
            critical_classified.sum()
            / max(int(actual_critical.sum()), 1)
        ),
        "manual_review": int(
            (
                dataset["action"] == "MANUAL_REVIEW"
            ).sum()
        ),
        "ticket_candidates": int(
            candidate.sum()
        ),
        "false_ticket_candidates": int(
            (candidate & ~actual_anomaly).sum()
        ),
        "correct_critical_ticket_candidates": int(
            (candidate & critical_classified).sum()
        ),
        "confidence_threshold": CONFIDENCE_THRESHOLD,
    }

    print("CloudGuard combined ML evaluation")
    print("Total windows:", len(dataset))

    print("\n--- DETECTION DECISIONS ---")
    print(dataset["decision"].value_counts())

    print("\n--- END-TO-END CONFUSION MATRIX ---")
    print(confusion)

    print("\n--- COMBINED METRICS ---")

    for name, value in metrics.items():

        if isinstance(value, float):
            print(f"{name}: {value:.4f}")
        else:
            print(f"{name}: {value}")

    print("\n--- RESULTS BY PRIORITY ---")

    for priority in PRIORITY_RANK:

        mask = (
            dataset["actual_priority"] == priority
        )

        actual = int(mask.sum())

        detected = int(
            (mask & flagged).sum()
        )

        correct = int(
            (
                mask
                & flagged
                & correct_priority
            ).sum()
        )

        print(
            f"{priority}: "
            f"actual={actual}, "
            f"detected={detected}, "
            f"correct_priority={correct}"
        )

    print("\n--- SIMULATED ACTIONS ---")
    print(dataset["action"].value_counts())

    output_columns = [
        "service_id",
        "window_start",
        "window_end",
        "is_synthetic",
        "is_anomaly",
        "actual_priority",
        "anomaly_score",
        "decision",
        "predicted_priority",
        "confidence",
        "action",
    ]

    predictions_path = (
        DATA_DIR / "combined_predictions.csv"
    )

    confusion_path = (
        DATA_DIR / "combined_confusion_matrix.csv"
    )

    metrics_path = (
        DATA_DIR / "combined_metrics.json"
    )

    dataset[output_columns].to_csv(
        predictions_path,
        index=False,
    )

    confusion.to_csv(confusion_path)

    metrics_path.write_text(
        json.dumps(metrics, indent=4),
        encoding="utf-8",
    )

    print("\nSaved:")
    print(predictions_path)
    print(confusion_path)
    print(metrics_path)

    print("\nModels modified: NO")
    print("Database modified: NO")
    print("Tickets created: 0")
    print("Production validated: NO")

    print("\nCombined pipeline evaluation completed")


if __name__ == "__main__":
    main()
