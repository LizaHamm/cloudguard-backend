
import numpy as np
import pandas as pd
import pytest

from app.ml.features import FEATURE_COLUMNS

from app.ml.anomaly_detector import (
    extract_features,
    train_detector,
    anomaly_scores,
    predict_anomalies,
    select_threshold,
    evaluate_detector,
)


@pytest.fixture(scope="module")
def dataset():

    rng = np.random.default_rng(42)

    normal = rng.uniform(
        0, 1, size=(100, len(FEATURE_COLUMNS))
    )

    anomalies = rng.uniform(
        10, 20, size=(20, len(FEATURE_COLUMNS))
    )

    data = pd.DataFrame(
        np.vstack([normal, anomalies]),
        columns=FEATURE_COLUMNS,
    )

    data["is_anomaly"] = (
        [False] * 100 + [True] * 20
    )

    return data


@pytest.fixture(scope="module")
def model(dataset):

    return train_detector(dataset)


def test_feature_extraction(dataset):

    features = extract_features(dataset)

    assert features.shape == (120, 14)

    assert list(features.columns) == FEATURE_COLUMNS


def test_missing_feature(dataset):

    invalid = dataset.drop(
        columns=[FEATURE_COLUMNS[0]]
    )

    with pytest.raises(ValueError):
        extract_features(invalid)


def test_non_finite_feature(dataset):

    invalid = dataset.copy()

    invalid.loc[
        0, FEATURE_COLUMNS[0]
    ] = np.nan

    with pytest.raises(ValueError):
        extract_features(invalid)


def test_empty_features(dataset):

    with pytest.raises(ValueError):
        extract_features(dataset.iloc[:0])


def test_model_training(model):

    assert model.n_features_in_ == 14
    assert len(model.estimators_) == 200
    assert model.random_state == 42


def test_training_uses_only_normal_windows(model):

    assert model.max_samples_ == 100


def test_score_shape(model, dataset):

    scores = anomaly_scores(model, dataset)

    assert scores.shape == (120,)
    assert np.isfinite(scores).all()


def test_score_range(model, dataset):

    scores = anomaly_scores(model, dataset)

    assert ((scores >= 0) & (scores <= 1)).all()


def test_anomalies_have_higher_scores(model, dataset):

    scores = anomaly_scores(model, dataset)

    labels = dataset["is_anomaly"].to_numpy()

    assert (
        scores[labels].mean()
        > scores[~labels].mean()
    )


def test_threshold_selection(model, dataset):

    threshold = select_threshold(model, dataset)

    assert 0 < threshold <= 1


def test_prediction_shape(model, dataset):

    threshold = select_threshold(model, dataset)

    scores, predictions = predict_anomalies(
        model, dataset, threshold
    )

    assert len(scores) == len(dataset)
    assert predictions.dtype == np.dtype(bool)

    assert np.array_equal(
        predictions,
        scores >= threshold,
    )


def test_metrics_range(model, dataset):

    threshold = select_threshold(model, dataset)

    metrics = evaluate_detector(
        model, dataset, threshold
    )

    for name in [
        "accuracy",
        "precision",
        "recall",
        "f1_score",
        "roc_auc",
        "average_precision",
        "false_positive_rate",
    ]:

        assert 0 <= metrics[name] <= 1


def test_confusion_matrix_counts(model, dataset):

    threshold = select_threshold(model, dataset)

    metrics = evaluate_detector(
        model, dataset, threshold
    )

    assert (
        metrics["true_negatives"]
        + metrics["false_positives"]
        == 100
    )

    assert (
        metrics["true_positives"]
        + metrics["false_negatives"]
        == 20
    )


def test_validation_requires_both_classes(
    model, dataset
):

    normal = dataset.loc[
        ~dataset["is_anomaly"]
    ]

    with pytest.raises(ValueError):
        select_threshold(model, normal)


def test_training_requires_normal_windows(dataset):

    anomalies = dataset.loc[
        dataset["is_anomaly"]
    ]

    with pytest.raises(ValueError):
        train_detector(anomalies)
