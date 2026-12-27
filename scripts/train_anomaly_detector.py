
"""Entrainement et evaluation du detecteur CloudGuard."""

import json
import time
from pathlib import Path
from datetime import datetime, timezone

import joblib
import pandas as pd
import sklearn

from app.ml.features import FEATURE_COLUMNS
from app.ml.anomaly_detector import (
    MODEL_NAME,
    MODEL_VERSION,
    train_detector,
    select_threshold,
    evaluate_detector,
    predict_anomalies,
)


DATA_DIR = Path("data/ml")
MODEL_DIR = Path("models")

MODEL_PATH = MODEL_DIR / "isolation_forest.joblib"
METADATA_PATH = MODEL_DIR / "anomaly_metadata.json"
METRICS_PATH = DATA_DIR / "anomaly_metrics.json"


def print_metrics(name, metrics):

    print(f"\n--- {name.upper()} ---")

    for key, value in metrics.items():

        if isinstance(value, float):
            print(f"{key}: {value:.4f}")
        else:
            print(f"{key}: {value}")


def main():

    train = pd.read_csv(
        DATA_DIR / "train_features.csv"
    )

    validation = pd.read_csv(
        DATA_DIR / "validation_features.csv"
    )

    test = pd.read_csv(
        DATA_DIR / "test_features.csv"
    )

    for dataset in [train, validation, test]:

        if not pd.api.types.is_bool_dtype(
            dataset["is_anomaly"]
        ):
            raise ValueError("Invalid anomaly labels")

        if not pd.api.types.is_bool_dtype(
            dataset["is_synthetic"]
        ):
            raise ValueError("Invalid synthetic labels")

        if not dataset["is_synthetic"].all():
            raise ValueError(
                "Expected synthetic training data"
            )

    print("CloudGuard anomaly detection")
    print("Model:", MODEL_NAME)
    print("Version:", MODEL_VERSION)
    print("Features:", len(FEATURE_COLUMNS))

    print(
        "Normal training windows:",
        int((~train["is_anomaly"]).sum()),
    )

    print("Validation windows:", len(validation))
    print("Test windows:", len(test))

    start = time.perf_counter()

    model = train_detector(train)

    duration = time.perf_counter() - start

    print("\nTraining completed")
    print("Training duration:", round(duration, 3), "s")

    threshold = select_threshold(
        model,
        validation,
    )

    print(
        "Selected threshold:",
        round(threshold, 6),
    )

    validation_metrics = evaluate_detector(
        model,
        validation,
        threshold,
    )

    test_metrics = evaluate_detector(
        model,
        test,
        threshold,
    )

    print_metrics(
        "validation",
        validation_metrics,
    )

    print_metrics(
        "test",
        test_metrics,
    )

    scores, predictions = predict_anomalies(
        model,
        test,
        threshold,
    )

    results = test[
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
    results["predicted_anomaly"] = predictions

    results.to_csv(
        DATA_DIR / "anomaly_test_predictions.csv",
        index=False,
    )

    MODEL_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    joblib.dump(model, MODEL_PATH)

    metadata = {
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "feature_columns": FEATURE_COLUMNS,
        "threshold": threshold,
        "score_direction": "higher_is_more_anomalous",
        "window_size_minutes": 5,
        "training_data": "synthetic",
        "training_normal_windows": int(
            (~train["is_anomaly"]).sum()
        ),
        "random_state": 42,
        "n_estimators": 200,
        "sklearn_version": sklearn.__version__,
        "trained_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "production_validated": False,
    }

    METADATA_PATH.write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )

    METRICS_PATH.write_text(
        json.dumps(
            {
                "validation": validation_metrics,
                "test": test_metrics,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("\nSaved artifacts:")
    print(MODEL_PATH)
    print(METADATA_PATH)
    print(METRICS_PATH)
    print(DATA_DIR / "anomaly_test_predictions.csv")

    print("\nTraining and evaluation completed")


if __name__ == "__main__":
    main()
