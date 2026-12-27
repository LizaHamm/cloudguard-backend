
"""Politique de decision pour les scores d'anomalie."""

import numpy as np


NORMAL = "NORMAL"
SUSPECT = "SUSPECT"
ANOMALY = "ANOMALY"


def classify_scores(
    scores,
    suspicion_threshold,
    anomaly_threshold,
):

    if not (
        0 < suspicion_threshold
        < anomaly_threshold <= 1
    ):
        raise ValueError("Invalid detection thresholds")

    scores = np.asarray(scores, dtype=float)

    if scores.ndim != 1:
        raise ValueError("Expected one-dimensional scores")

    if not np.isfinite(scores).all():
        raise ValueError("Invalid anomaly scores")

    if ((scores < 0) | (scores > 1)).any():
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
