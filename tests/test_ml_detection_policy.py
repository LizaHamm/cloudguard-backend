
import numpy as np
import pytest

from app.ml.detection_policy import classify_scores


def test_normal_scores():

    result = classify_scores(
        [0.2, 0.4, 0.59],
        0.60,
        0.70,
    )

    assert result.tolist() == [
        "NORMAL", "NORMAL", "NORMAL"
    ]


def test_suspect_scores():

    result = classify_scores(
        [0.60, 0.65, 0.69],
        0.60,
        0.70,
    )

    assert result.tolist() == [
        "SUSPECT", "SUSPECT", "SUSPECT"
    ]


def test_anomaly_scores():

    result = classify_scores(
        [0.70, 0.85, 1.0],
        0.60,
        0.70,
    )

    assert result.tolist() == [
        "ANOMALY", "ANOMALY", "ANOMALY"
    ]


def test_mixed_scores():

    result = classify_scores(
        [0.2, 0.65, 0.8],
        0.60,
        0.70,
    )

    assert result.tolist() == [
        "NORMAL", "SUSPECT", "ANOMALY"
    ]


def test_exact_threshold_boundaries():

    result = classify_scores(
        [
            np.nextafter(0.60, 0),
            0.60,
            np.nextafter(0.70, 0),
            0.70,
        ],
        0.60,
        0.70,
    )

    assert result.tolist() == [
        "NORMAL",
        "SUSPECT",
        "SUSPECT",
        "ANOMALY",
    ]


@pytest.mark.parametrize(
    "low,high",
    [
        (0.8, 0.6),
        (0.6, 0.6),
        (-0.1, 0.7),
        (0.6, 1.1),
    ],
)
def test_invalid_thresholds(low, high):

    with pytest.raises(ValueError):
        classify_scores([0.5], low, high)


@pytest.mark.parametrize(
    "scores",
    [
        [np.nan],
        [np.inf],
        [-0.1],
        [1.1],
        [[0.5, 0.6]],
    ],
)
def test_invalid_scores(scores):

    with pytest.raises(ValueError):
        classify_scores(scores, 0.60, 0.70)


def test_empty_scores():

    result = classify_scores(
        [],
        0.60,
        0.70,
    )

    assert len(result) == 0
