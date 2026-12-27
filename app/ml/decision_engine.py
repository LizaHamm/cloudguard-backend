
"""CloudGuard ML decision engine."""

import math

from app.ml.priority_dataset import PRIORITY_RANK


NO_ACTION = "NO_ACTION"
MANUAL_REVIEW = "MANUAL_REVIEW"
TICKET_CANDIDATE = "TICKET_CANDIDATE"

DEFAULT_CONFIDENCE_THRESHOLD = 0.80


def decide_action(
    detection,
    predicted_priority=None,
    confidence=None,
    *,
    confidence_threshold=DEFAULT_CONFIDENCE_THRESHOLD,
):

    if (
        not math.isfinite(confidence_threshold)
        or not 0 < confidence_threshold <= 1
    ):
        raise ValueError("Invalid confidence threshold")

    if detection not in {
        "NORMAL",
        "SUSPECT",
        "ANOMALY",
    }:
        raise ValueError("Invalid detection decision")

    if detection == "NORMAL":

        if (
            predicted_priority not in {None, "NORMAL"}
            or confidence is not None
        ):
            raise ValueError(
                "Normal windows must not have a priority prediction"
            )

        return NO_ACTION

    if predicted_priority not in PRIORITY_RANK:
        raise ValueError("Invalid predicted priority")

    if confidence is None:
        raise ValueError("Missing prediction confidence")

    if (
        not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        raise ValueError("Invalid prediction confidence")

    if detection == "SUSPECT":
        return MANUAL_REVIEW

    if confidence < confidence_threshold:
        return MANUAL_REVIEW

    return TICKET_CANDIDATE
