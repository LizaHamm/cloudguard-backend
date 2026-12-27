
"""Detection d'anomalies avec Isolation Forest."""

import numpy as np

from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
    accuracy_score,
    average_precision_score,
    roc_auc_score,
)

from app.ml.features import FEATURE_COLUMNS


MODEL_NAME = "IsolationForest"
MODEL_VERSION = "1.0.0"


def extract_features(dataset):

    missing = set(FEATURE_COLUMNS) - set(dataset.columns)

    if missing:
        raise ValueError(
            f"Missing features: {sorted(missing)}"
        )

    features = dataset[FEATURE_COLUMNS].astype(float)

    if features.empty:
        raise ValueError("Empty feature matrix")

    if not np.isfinite(features.to_numpy()).all():
        raise ValueError("Invalid feature values")

    return features


def train_detector(dataset):

    normal = dataset.loc[
        ~dataset["is_anomaly"]
    ]

    features = extract_features(normal)

    model = IsolationForest(
        n_estimators=200,
        max_samples="auto",
        contamination="auto",
        random_state=42,
        n_jobs=-1,
    )

    model.fit(features)

    return model


def anomaly_scores(model, dataset):
    """Un score plus eleve indique une anomalie."""

    features = extract_features(dataset)

    return -model.score_samples(features)


def predict_anomalies(model, dataset, threshold):

    scores = anomaly_scores(model, dataset)

    predictions = scores >= threshold

    return scores, predictions


def select_threshold(model, validation):

    scores = anomaly_scores(model, validation)

    labels = validation["is_anomaly"].to_numpy(
        dtype=bool
    )

    if len(np.unique(labels)) != 2:
        raise ValueError(
            "Validation must contain both classes"
        )

    candidates = np.unique(scores)

    best_threshold = None
    best_key = (-1.0, -1.0, -1.0)

    for threshold in candidates:

        predictions = scores >= threshold

        f1 = f1_score(
            labels,
            predictions,
            zero_division=0,
        )

        precision = precision_score(
            labels,
            predictions,
            zero_division=0,
        )

        # A F1 egal, privilegier la precision.
        key = (f1, precision, float(threshold))

        if key > best_key:
            best_key = key
            best_threshold = float(threshold)

    return best_threshold


def evaluate_detector(model, dataset, threshold):

    labels = dataset["is_anomaly"].to_numpy(
        dtype=bool
    )

    scores, predictions = predict_anomalies(
        model,
        dataset,
        threshold,
    )

    tn, fp, fn, tp = confusion_matrix(
        labels,
        predictions,
        labels=[False, True],
    ).ravel()

    return {
        "accuracy": float(
            accuracy_score(labels, predictions)
        ),
        "precision": float(
            precision_score(
                labels,
                predictions,
                zero_division=0,
            )
        ),
        "recall": float(
            recall_score(
                labels,
                predictions,
                zero_division=0,
            )
        ),
        "f1_score": float(
            f1_score(
                labels,
                predictions,
                zero_division=0,
            )
        ),
        "roc_auc": float(
            roc_auc_score(labels, scores)
        ),
        "average_precision": float(
            average_precision_score(labels, scores)
        ),
        "false_positive_rate": (
            float(fp / (fp + tn))
            if fp + tn else 0.0
        ),
        "true_negatives": int(tn),
        "false_positives": int(fp),
        "false_negatives": int(fn),
        "true_positives": int(tp),
    }
