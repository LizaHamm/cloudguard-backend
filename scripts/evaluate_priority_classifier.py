
"""Evaluation finale du classificateur de priorites."""

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn

from app.ml.features import FEATURE_COLUMNS

from app.ml.priority_classifier import (
    MODEL_VERSION,
    PRIORITIES,
    build_models,
    extract_priority_data,
    evaluate_model,
)

from scripts.train_priority_classifier import (
    print_metrics,
)


DATA_DIR = Path("data/ml")
MODEL_DIR = Path("models")

SELECTED_MODEL = "LogisticRegression"


def load_dataset(name):

    dataset = pd.read_csv(
        DATA_DIR / f"priority_{name}.csv"
    )

    if not pd.api.types.is_bool_dtype(
        dataset["is_synthetic"]
    ):
        raise ValueError(
            "Invalid synthetic provenance"
        )

    if not dataset["is_synthetic"].all():
        raise ValueError(
            "Expected synthetic data"
        )

    return dataset


def evaluate_split(model, dataset, name):

    print(f"\n--- {name.upper()} ---")

    print("Windows:", len(dataset))

    metrics = evaluate_model(
        model,
        dataset,
    )

    print_metrics(metrics)

    features, labels = extract_priority_data(
        dataset
    )

    predictions = model.predict(features)

    probabilities = model.predict_proba(
        features
    )

    assert np.isfinite(probabilities).all()

    assert np.allclose(
        probabilities.sum(axis=1),
        1.0,
    )

    results = dataset[
        [
            "service_id",
            "window_start",
            "window_end",
            "is_synthetic",
        ]
    ].copy()

    results["actual_priority"] = labels

    results["predicted_priority"] = predictions

    results["confidence"] = probabilities.max(
        axis=1
    )

    for index, priority in enumerate(
        model.classes_
    ):

        results[
            f"probability_{priority.lower()}"
        ] = probabilities[:, index]

    results["correct"] = (
        results["actual_priority"]
        == results["predicted_priority"]
    )

    output = (
        DATA_DIR
        / f"priority_{name}_predictions.csv"
    )

    results.to_csv(
        output,
        index=False,
    )

    print("\nMean confidence:")

    print(
        f"{results['confidence'].mean():.4f}"
    )

    print("Saved:", output)

    return metrics


def main():

    train = load_dataset("train")

    validation = load_dataset("validation")

    test = load_dataset("test")

    holdout = load_dataset("holdout")

    comparison = pd.read_csv(
        DATA_DIR
        / "priority_model_comparison.csv"
    )

    assert (
        comparison.iloc[0]["model"]
        == SELECTED_MODEL
    )

    features, labels = extract_priority_data(
        train
    )

    model = build_models()[SELECTED_MODEL]

    model.fit(features, labels)

    print("CloudGuard priority classification")

    print("Selected model:", SELECTED_MODEL)

    print("Model version:", MODEL_VERSION)

    print("Training windows:", len(train))

    print(
        "Model selection dataset: validation"
    )

    previous_metrics = json.loads(
        (
            DATA_DIR
            / "priority_validation_metrics.json"
        ).read_text(encoding="utf-8")
    )

    validation_metrics = evaluate_model(
        model,
        validation,
    )

    assert np.isclose(
        validation_metrics["macro_f1"],
        previous_metrics[
            SELECTED_MODEL
        ]["macro_f1"],
    )

    assert (
        validation_metrics["confusion_matrix"]
        == previous_metrics[
            SELECTED_MODEL
        ]["confusion_matrix"]
    )

    print("Validation reproducibility: OK")

    metrics = {}

    for name, dataset in [
        ("validation", validation),
        ("test", test),
        ("holdout", holdout),
    ]:

        metrics[name] = evaluate_split(
            model,
            dataset,
            name,
        )

    MODEL_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    model_path = (
        MODEL_DIR
        / "priority_classifier.joblib"
    )

    joblib.dump(
        model,
        model_path,
    )

    metadata = {
        "model_name": SELECTED_MODEL,

        "model_version": MODEL_VERSION,

        "feature_columns": FEATURE_COLUMNS,

        "priorities": PRIORITIES,

        "model_classes":
            model.classes_.tolist(),

        "training_windows": len(train),

        "training_data": "synthetic",

        "selection_dataset": "validation",

        "selection_metric": "macro_f1",

        "window_size_minutes": 5,

        "priority_aggregation": "maximum",

        "sklearn_version":
            sklearn.__version__,

        "trained_at":
            datetime.now(
                timezone.utc
            ).isoformat(),

        "probabilities_calibrated": False,

        "production_validated": False,

        "automatic_ticket_creation_enabled":
            False,
    }

    metadata_path = (
        MODEL_DIR
        / "priority_metadata.json"
    )

    metadata_path.write_text(
        json.dumps(metadata, indent=2),
        encoding="utf-8",
    )

    metrics_path = (
        DATA_DIR
        / "priority_final_metrics.json"
    )

    metrics_path.write_text(
        json.dumps(metrics, indent=2),
        encoding="utf-8",
    )

    summary = pd.DataFrame([
        {
            "dataset": name,

            "accuracy":
                values["accuracy"],

            "macro_f1":
                values["macro_f1"],

            "critical_recall":
                values["critical_recall"],

            "underestimation_rate":
                values["underestimation_rate"],

            "mean_priority_error":
                values["mean_priority_error"],
        }

        for name, values in metrics.items()
    ])

    print("\n--- FINAL RESULTS ---")

    print(
        summary.to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}",
        )
    )

    print("\nSaved:")
    print(model_path)
    print(metadata_path)
    print(metrics_path)

    print("\nModel selection: COMPLETED")
    print("Test evaluation: COMPLETED")
    print("Holdout evaluation: COMPLETED")
    print("Probability calibration: NOT PERFORMED")
    print("Production validated: NO")
    print("Automatic ticket creation: DISABLED")

    print("\nPriority classifier evaluation completed")


if __name__ == "__main__":
    main()
