
"""Optimisation du seuil de detection CloudGuard."""

import numpy as np
import pandas as pd

from sklearn.metrics import (
    confusion_matrix,
    precision_score,
    recall_score,
    f1_score,
    fbeta_score,
)


def evaluate_threshold(labels, scores, threshold):

    predictions = scores >= threshold

    tn, fp, fn, tp = confusion_matrix(
        labels,
        predictions,
        labels=[False, True],
    ).ravel()

    return {
        "threshold": float(threshold),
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
        "f1": float(
            f1_score(
                labels,
                predictions,
                zero_division=0,
            )
        ),
        "f2": float(
            fbeta_score(
                labels,
                predictions,
                beta=2,
                zero_division=0,
            )
        ),
        "false_positive_rate": (
            float(fp / (fp + tn))
            if fp + tn else 0.0
        ),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


def build_threshold_table(labels, scores):

    labels = np.asarray(labels)
    scores = np.asarray(scores, dtype=float)

    if labels.ndim != 1 or scores.ndim != 1:
        raise ValueError("Expected one-dimensional arrays")

    if labels.dtype != np.dtype(bool):
        raise ValueError("Expected boolean labels")

    if len(labels) != len(scores):
        raise ValueError("Inconsistent input lengths")

    if len(np.unique(labels)) != 2:
        raise ValueError("Both classes are required")

    if not np.isfinite(scores).all():
        raise ValueError("Invalid anomaly scores")

    thresholds = np.append(
        np.unique(scores),
        np.nextafter(scores.max(), np.inf),
    )

    records = [
        evaluate_threshold(
            labels,
            scores,
            threshold,
        )
        for threshold in thresholds
    ]

    return pd.DataFrame(records)


def select_strategies(
    table,
    min_recall=0.90,
    max_fpr=0.02,
):

    strategies = {}

    strategies["best_f1"] = (
        table.sort_values(
            ["f1", "precision", "threshold"],
            ascending=False,
        ).iloc[0].to_dict()
    )

    strategies["best_f2"] = (
        table.sort_values(
            ["f2", "precision", "threshold"],
            ascending=False,
        ).iloc[0].to_dict()
    )

    high_recall = table.loc[
        table["recall"] >= min_recall
    ]

    strategies["recall_target"] = (
        high_recall.sort_values(
            [
                "false_positive_rate",
                "precision",
                "recall",
                "threshold",
            ],
            ascending=[True, False, False, False],
        ).iloc[0].to_dict()
        if not high_recall.empty
        else None
    )

    low_fpr = table.loc[
        table["false_positive_rate"] <= max_fpr
    ]

    strategies["limited_false_positives"] = (
        low_fpr.sort_values(
            [
                "recall",
                "false_positive_rate",
                "precision",
                "threshold",
            ],
            ascending=[False, True, False, False],
        ).iloc[0].to_dict()
        if not low_fpr.empty
        else None
    )

    return strategies
