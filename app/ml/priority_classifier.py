"""Classification automatique des priorites CloudGuard."""

import numpy as np

from sklearn.dummy import DummyClassifier
from sklearn.ensemble import (
    RandomForestClassifier,
    GradientBoostingClassifier,
)
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
)

from app.ml.features import FEATURE_COLUMNS
from app.ml.priority_dataset import PRIORITY_RANK


MODEL_VERSION = "1.0.0"

PRIORITIES = list(PRIORITY_RANK)

RANDOM_STATE = 42


def extract_priority_data(dataset):

    required = set(
        FEATURE_COLUMNS + ["target_priority"]
    )

    missing = required - set(dataset.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    if dataset.empty:
        raise ValueError("Empty priority dataset")

    features = dataset[
        FEATURE_COLUMNS
    ].to_numpy(dtype=float)

    if not np.isfinite(features).all():
        raise ValueError("Invalid feature values")

    labels = dataset["target_priority"]

    if not labels.isin(PRIORITIES).all():
        raise ValueError("Invalid priority labels")

    return features, labels.to_numpy()


def build_models():

    return {
        "DummyClassifier": DummyClassifier(
            strategy="most_frequent",
            random_state=RANDOM_STATE,
        ),

        "LogisticRegression": Pipeline([
            ("scaler", StandardScaler()),
            (
                "classifier",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=2000,
                    random_state=RANDOM_STATE,
                ),
            ),
        ]),

        "RandomForest": RandomForestClassifier(
            n_estimators=200,
            max_depth=6,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),

        "GradientBoosting": GradientBoostingClassifier(
            n_estimators=100,
            learning_rate=0.05,
            max_depth=2,
            min_samples_leaf=2,
            random_state=RANDOM_STATE,
        ),
    }


def train_models(dataset):

    features, labels = extract_priority_data(
        dataset
    )

    if set(labels) != set(PRIORITIES):
        raise ValueError(
            "Training dataset must contain all priorities"
        )

    models = build_models()

    for model in models.values():

        model.fit(features, labels)

    return models


def evaluate_priority_predictions(
    labels,
    predictions,
):

    labels = np.asarray(labels)

    predictions = np.asarray(predictions)

    if (
        labels.ndim != 1
        or predictions.ndim != 1
        or len(labels) != len(predictions)
        or len(labels) == 0
    ):
        raise ValueError("Invalid prediction dimensions")

    if not set(labels).issubset(PRIORITIES):
        raise ValueError("Invalid actual priorities")

    if not set(predictions).issubset(PRIORITIES):
        raise ValueError("Invalid predicted priorities")

    actual_ranks = np.array([
        PRIORITY_RANK[label]
        for label in labels
    ])

    predicted_ranks = np.array([
        PRIORITY_RANK[label]
        for label in predictions
    ])

    critical_mask = labels == "CRITICAL"

    critical_count = int(
        critical_mask.sum()
    )

    critical_detected = int(
        (
            critical_mask
            & (predictions == "CRITICAL")
        ).sum()
    )

    critical_underestimated = int(
        (
            critical_mask
            & (predictions != "CRITICAL")
        ).sum()
    )

    matrix = confusion_matrix(
        labels,
        predictions,
        labels=PRIORITIES,
    )

    class_recalls = recall_score(
        labels,
        predictions,
        labels=PRIORITIES,
        average=None,
        zero_division=0,
    )

    return {
        "accuracy": float(
            accuracy_score(labels, predictions)
        ),

        "balanced_accuracy": float(
            balanced_accuracy_score(
                labels, predictions
            )
        ),

        "macro_precision": float(
            precision_score(
                labels,
                predictions,
                labels=PRIORITIES,
                average="macro",
                zero_division=0,
            )
        ),

        "macro_recall": float(
            recall_score(
                labels,
                predictions,
                labels=PRIORITIES,
                average="macro",
                zero_division=0,
            )
        ),

        "macro_f1": float(
            f1_score(
                labels,
                predictions,
                labels=PRIORITIES,
                average="macro",
                zero_division=0,
            )
        ),

        "weighted_f1": float(
            f1_score(
                labels,
                predictions,
                average="weighted",
                zero_division=0,
            )
        ),

        "critical_recall": (
            critical_detected / critical_count
            if critical_count
            else None
        ),

        "critical_count": critical_count,

        "critical_underestimated":
            critical_underestimated,

        "underestimation_rate": float(
            np.mean(predicted_ranks < actual_ranks)
        ),

        "overestimation_rate": float(
            np.mean(predicted_ranks > actual_ranks)
        ),

        "mean_priority_error": float(
            np.mean(
                np.abs(
                    predicted_ranks - actual_ranks
                )
            )
        ),

        "class_recall": {
            priority: float(value)
            for priority, value in zip(
                PRIORITIES, class_recalls
            )
        },

        "confusion_matrix": matrix.tolist(),
    }


def evaluate_model(model, dataset):

    features, labels = extract_priority_data(
        dataset
    )

    predictions = model.predict(features)

    return evaluate_priority_predictions(
        labels,
        predictions,
    )
