
"""Unit tests for CloudGuard priority classification."""

import numpy as np
import pandas as pd
import pytest

from app.ml.features import FEATURE_COLUMNS

from app.ml.priority_classifier import (
    PRIORITIES,
    extract_priority_data,
    build_models,
    train_models,
    evaluate_priority_predictions,
    evaluate_model,
)


@pytest.fixture
def priority_dataset():

    rng = np.random.default_rng(42)

    rows = []

    for index, priority in enumerate(PRIORITIES):

        for _ in range(12):

            values = rng.normal(
                loc=index * 5 + 1,
                scale=0.1,
                size=len(FEATURE_COLUMNS),
            )

            row = dict(
                zip(FEATURE_COLUMNS, values)
            )

            row["target_priority"] = priority

            rows.append(row)

    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def trained_models():

    rng = np.random.default_rng(42)

    rows = []

    for index, priority in enumerate(PRIORITIES):

        for _ in range(12):

            row = dict(zip(
                FEATURE_COLUMNS,
                rng.normal(
                    index * 5 + 1,
                    0.1,
                    len(FEATURE_COLUMNS),
                ),
            ))

            row["target_priority"] = priority

            rows.append(row)

    return train_models(pd.DataFrame(rows))


def test_priority_order():

    assert PRIORITIES == [
        "LOW",
        "MEDIUM",
        "HIGH",
        "CRITICAL",
    ]


def test_extract_priority_data(priority_dataset):

    features, labels = extract_priority_data(
        priority_dataset
    )

    assert features.shape == (48, 14)

    assert labels.shape == (48,)

    assert np.isfinite(features).all()

    assert set(labels) == set(PRIORITIES)


def test_target_excluded_from_features(
    priority_dataset,
):

    features, _ = extract_priority_data(
        priority_dataset
    )

    expected = priority_dataset[
        FEATURE_COLUMNS
    ].to_numpy(dtype=float)

    np.testing.assert_array_equal(
        features,
        expected,
    )


def test_missing_feature(priority_dataset):

    dataset = priority_dataset.drop(
        columns=FEATURE_COLUMNS[0]
    )

    with pytest.raises(ValueError):

        extract_priority_data(dataset)


def test_missing_target(priority_dataset):

    dataset = priority_dataset.drop(
        columns="target_priority"
    )

    with pytest.raises(ValueError):

        extract_priority_data(dataset)


def test_empty_dataset(priority_dataset):

    with pytest.raises(ValueError):

        extract_priority_data(
            priority_dataset.iloc[:0]
        )


@pytest.mark.parametrize(
    "value",
    [np.nan, np.inf, -np.inf],
)
def test_invalid_features(
    priority_dataset,
    value,
):

    priority_dataset.loc[
        0, FEATURE_COLUMNS[0]
    ] = value

    with pytest.raises(ValueError):

        extract_priority_data(priority_dataset)


@pytest.mark.parametrize(
    "label",
    ["UNKNOWN", "NORMAL", None],
)
def test_invalid_priority(
    priority_dataset,
    label,
):

    priority_dataset.loc[
        0, "target_priority"
    ] = label

    with pytest.raises(ValueError):

        extract_priority_data(priority_dataset)


def test_model_configurations():

    models = build_models()

    assert set(models) == {
        "DummyClassifier",
        "LogisticRegression",
        "RandomForest",
        "GradientBoosting",
    }


def test_training_requires_all_classes(
    priority_dataset,
):

    dataset = priority_dataset.loc[
        priority_dataset["target_priority"]
        != "CRITICAL"
    ]

    with pytest.raises(ValueError):

        train_models(dataset)


def test_all_models_trained(trained_models):

    for model in trained_models.values():

        assert set(model.classes_) == set(
            PRIORITIES
        )


def test_logistic_predictions(
    trained_models,
    priority_dataset,
):

    model = trained_models[
        "LogisticRegression"
    ]

    features, labels = extract_priority_data(
        priority_dataset
    )

    predictions = model.predict(features)

    assert predictions.shape == labels.shape

    assert set(predictions).issubset(
        PRIORITIES
    )


def test_probability_distribution(
    trained_models,
    priority_dataset,
):

    model = trained_models[
        "LogisticRegression"
    ]

    features, _ = extract_priority_data(
        priority_dataset
    )

    probabilities = model.predict_proba(
        features
    )

    assert probabilities.shape == (48, 4)

    assert np.isfinite(probabilities).all()

    assert (probabilities >= 0).all()

    assert (probabilities <= 1).all()

    np.testing.assert_allclose(
        probabilities.sum(axis=1),
        1.0,
    )


def test_perfect_classification():

    metrics = evaluate_priority_predictions(
        PRIORITIES,
        PRIORITIES,
    )

    assert metrics["accuracy"] == 1.0

    assert metrics["macro_f1"] == 1.0

    assert metrics["critical_recall"] == 1.0

    assert metrics["underestimation_rate"] == 0

    assert metrics["overestimation_rate"] == 0

    assert metrics["mean_priority_error"] == 0


def test_critical_underestimation():

    metrics = evaluate_priority_predictions(
        ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
        ["LOW", "MEDIUM", "HIGH", "HIGH"],
    )

    assert metrics["accuracy"] == 0.75

    assert metrics["critical_recall"] == 0

    assert metrics["critical_underestimated"] == 1

    assert metrics["underestimation_rate"] == 0.25

    assert metrics["mean_priority_error"] == 0.25


def test_priority_overestimation():

    metrics = evaluate_priority_predictions(
        ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
        ["CRITICAL", "MEDIUM", "HIGH", "CRITICAL"],
    )

    assert metrics["overestimation_rate"] == 0.25

    assert metrics["underestimation_rate"] == 0

    assert metrics["mean_priority_error"] == 0.75


def test_confusion_matrix_order():

    metrics = evaluate_priority_predictions(
        PRIORITIES,
        PRIORITIES,
    )

    np.testing.assert_array_equal(
        metrics["confusion_matrix"],
        np.eye(4, dtype=int),
    )


def test_no_critical_examples():

    metrics = evaluate_priority_predictions(
        ["LOW", "MEDIUM", "HIGH"],
        ["LOW", "MEDIUM", "HIGH"],
    )

    assert metrics["critical_count"] == 0

    assert metrics["critical_recall"] is None


def test_invalid_actual_labels():

    with pytest.raises(ValueError):

        evaluate_priority_predictions(
            ["UNKNOWN"],
            ["HIGH"],
        )


def test_invalid_predicted_labels():

    with pytest.raises(ValueError):

        evaluate_priority_predictions(
            ["HIGH"],
            ["UNKNOWN"],
        )


def test_mismatched_prediction_lengths():

    with pytest.raises(ValueError):

        evaluate_priority_predictions(
            ["LOW", "HIGH"],
            ["LOW"],
        )


def test_empty_predictions():

    with pytest.raises(ValueError):

        evaluate_priority_predictions([], [])


def test_invalid_prediction_dimensions():

    with pytest.raises(ValueError):

        evaluate_priority_predictions(
            [["LOW", "HIGH"]],
            [["LOW", "HIGH"]],
        )


def test_model_evaluation(
    trained_models,
    priority_dataset,
):

    model = trained_models[
        "LogisticRegression"
    ]

    metrics = evaluate_model(
        model,
        priority_dataset,
    )

    assert 0 <= metrics["accuracy"] <= 1

    assert 0 <= metrics["macro_f1"] <= 1

    assert 0 <= metrics["critical_recall"] <= 1

    assert metrics["critical_count"] == 12

    assert np.asarray(
        metrics["confusion_matrix"]
    ).sum() == 48
