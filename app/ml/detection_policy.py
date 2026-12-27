"""Politique de decision pour les scores d'anomalie."""

import math

import numpy as np


NORMAL = "NORMAL"
SUSPECT = "SUSPECT"
ANOMALY = "ANOMALY"


def classify_scores(
    scores,
    suspicion_threshold,
    anomaly_threshold,
):
    if not math.isfinite(suspicion_threshold):
        raise ValueError("Invalid detection thresholds")

    if not math.isfinite(anomaly_threshold):
        raise ValueError("Invalid detection thresholds")

    if suspicion_threshold <= 0:
        raise ValueError("Invalid detection thresholds")

    if anomaly_threshold > 1:
        raise ValueError("Invalid detection thresholds")

    if suspicion_threshold >= anomaly_threshold:
        raise ValueError("Invalid detection thresholds")

    scores = np.asarray(scores, dtype=float)

    if scores.ndim != 1:
        raise ValueError("Expected one-dimensional scores")

    if not np.isfinite(scores).all():
        raise ValueError("Invalid anomaly scores")

    if scores.size:
        if float(scores.min()) < 0 or float(scores.max()) > 1:
            raise ValueError("Scores outside valid range")

    decisions = np.full(
        scores.shape,
        NORMAL,
        dtype="<U10",
    )

    decisions[
        scores >= suspicion_threshold
    ] = SUSPECT

    decisions[
        scores >= anomaly_threshold
    ] = ANOMALY

    return decisions