
"""Unit tests for CloudGuard ML decision engine."""

import pytest

from app.ml.decision_engine import (
    decide_action,
    NO_ACTION,
    MANUAL_REVIEW,
    TICKET_CANDIDATE,
    DEFAULT_CONFIDENCE_THRESHOLD,
)


def test_default_threshold():

    assert DEFAULT_CONFIDENCE_THRESHOLD == 0.80


def test_normal_window():

    assert decide_action("NORMAL") == NO_ACTION


def test_normal_explicit_priority():

    assert decide_action(
        "NORMAL", "NORMAL"
    ) == NO_ACTION


def test_normal_with_anomalous_priority():

    with pytest.raises(ValueError):

        decide_action("NORMAL", "HIGH")


def test_normal_with_confidence():

    with pytest.raises(ValueError):

        decide_action("NORMAL", confidence=0.90)


@pytest.mark.parametrize(
    "priority",
    ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
)
def test_suspect_requires_review(priority):

    assert decide_action(
        "SUSPECT",
        priority,
        0.99,
    ) == MANUAL_REVIEW


@pytest.mark.parametrize(
    "priority",
    ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
)
def test_anomaly_ticket_candidate(priority):

    assert decide_action(
        "ANOMALY",
        priority,
        0.95,
    ) == TICKET_CANDIDATE


def test_low_confidence_anomaly():

    assert decide_action(
        "ANOMALY",
        "HIGH",
        0.52,
    ) == MANUAL_REVIEW


def test_low_confidence_critical():

    assert decide_action(
        "ANOMALY",
        "CRITICAL",
        0.60,
    ) == MANUAL_REVIEW


def test_exact_threshold():

    assert decide_action(
        "ANOMALY",
        "HIGH",
        0.80,
    ) == TICKET_CANDIDATE


def test_below_threshold():

    assert decide_action(
        "ANOMALY",
        "HIGH",
        0.7999,
    ) == MANUAL_REVIEW


def test_custom_threshold():

    assert decide_action(
        "ANOMALY",
        "HIGH",
        0.85,
        confidence_threshold=0.90,
    ) == MANUAL_REVIEW


@pytest.mark.parametrize(
    "threshold",
    [0, -0.1, 1.1, float("nan"), float("inf")],
)
def test_invalid_threshold(threshold):

    with pytest.raises(ValueError):

        decide_action(
            "ANOMALY",
            "HIGH",
            0.95,
            confidence_threshold=threshold,
        )


@pytest.mark.parametrize(
    "confidence",
    [
        None,
        -0.1,
        1.1,
        float("nan"),
        float("inf"),
    ],
)
def test_invalid_confidence(confidence):

    with pytest.raises(ValueError):

        decide_action(
            "ANOMALY",
            "HIGH",
            confidence,
        )


@pytest.mark.parametrize(
    "priority",
    [None, "NORMAL", "UNKNOWN"],
)
def test_invalid_priority(priority):

    with pytest.raises(ValueError):

        decide_action(
            "ANOMALY",
            priority,
            0.95,
        )


def test_invalid_detection():

    with pytest.raises(ValueError):

        decide_action(
            "UNKNOWN",
            "HIGH",
            0.95,
        )


def test_previous_critical_underestimation():

    assert decide_action(
        "ANOMALY",
        "HIGH",
        0.52227,
    ) == MANUAL_REVIEW


def test_maximum_confidence():

    assert decide_action(
        "ANOMALY",
        "CRITICAL",
        1.0,
    ) == TICKET_CANDIDATE


def test_zero_confidence():

    assert decide_action(
        "ANOMALY",
        "HIGH",
        0.0,
    ) == MANUAL_REVIEW
