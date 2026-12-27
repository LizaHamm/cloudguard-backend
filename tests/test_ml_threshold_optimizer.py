
import numpy as np
import pytest

from app.ml.threshold_optimizer import (
    evaluate_threshold,
    build_threshold_table,
    select_strategies,
)


@pytest.fixture
def sample():

    labels = np.array([
        False, False, False, False,
        True, True,
    ])

    scores = np.array([
        0.20, 0.30, 0.40, 0.65,
        0.60, 0.90,
    ])

    return labels, scores


def test_threshold_metrics(sample):

    labels, scores = sample

    result = evaluate_threshold(
        labels, scores, 0.60
    )

    assert result["tp"] == 2
    assert result["fp"] == 1
    assert result["tn"] == 3
    assert result["fn"] == 0

    assert result["recall"] == 1.0

    assert result["precision"] == pytest.approx(
        2 / 3
    )

    assert result["false_positive_rate"] == 0.25


def test_threshold_table(sample):

    labels, scores = sample

    table = build_threshold_table(
        labels, scores
    )

    assert len(table) == 7

    assert table["threshold"].is_monotonic_increasing


def test_threshold_above_maximum(sample):

    labels, scores = sample

    table = build_threshold_table(
        labels, scores
    )

    last = table.iloc[-1]

    assert last["tp"] == 0
    assert last["fp"] == 0


def test_best_f1_strategy(sample):

    labels, scores = sample

    table = build_threshold_table(
        labels, scores
    )

    strategies = select_strategies(table)

    assert strategies["best_f1"]["f1"] == (
        table["f1"].max()
    )


def test_best_f2_strategy(sample):

    labels, scores = sample

    table = build_threshold_table(
        labels, scores
    )

    strategies = select_strategies(table)

    assert strategies["best_f2"]["f2"] == (
        table["f2"].max()
    )


def test_recall_target(sample):

    labels, scores = sample

    table = build_threshold_table(
        labels, scores
    )

    strategies = select_strategies(
        table, min_recall=0.90
    )

    assert (
        strategies["recall_target"]["recall"]
        >= 0.90
    )


def test_false_positive_limit(sample):

    labels, scores = sample

    table = build_threshold_table(
        labels, scores
    )

    strategies = select_strategies(
        table, max_fpr=0.02
    )

    assert (
        strategies["limited_false_positives"]
        ["false_positive_rate"] <= 0.02
    )


def test_single_class_rejected():

    with pytest.raises(ValueError):

        build_threshold_table(
            [False, False],
            [0.2, 0.3],
        )


def test_invalid_label_type():

    with pytest.raises(ValueError):

        build_threshold_table(
            [0, 1],
            [0.2, 0.8],
        )


def test_inconsistent_lengths():

    with pytest.raises(ValueError):

        build_threshold_table(
            [False, True],
            [0.2],
        )


@pytest.mark.parametrize(
    "invalid_score",
    [np.nan, np.inf, -np.inf],
)
def test_non_finite_scores(invalid_score):

    with pytest.raises(ValueError):

        build_threshold_table(
            [False, True],
            [0.2, invalid_score],
        )


def test_invalid_dimensions():

    with pytest.raises(ValueError):

        build_threshold_table(
            [[False, True]],
            [[0.2, 0.8]],
        )
