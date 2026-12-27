
"""Unit tests for priority dataset preparation."""

import pandas as pd
import pytest

from app.ml.features import FEATURE_COLUMNS

from app.ml.priority_dataset import (
    PRIORITY_RANK,
    build_priority_labels,
    build_priority_dataset,
)


@pytest.fixture
def logs():

    return pd.DataFrame({
        "service_id": [1, 1, 1, 1, 2, 1],
        "logged_at": pd.to_datetime([
            "2026-12-01T10:00:00Z",
            "2026-12-01T10:01:00Z",
            "2026-12-01T10:02:00Z",
            "2026-12-01T10:05:00Z",
            "2026-12-01T10:01:00Z",
            "2026-12-01T10:01:00Z",
        ], utc=True),
        "is_anomaly": [
            True, True, False,
            True, True, True,
        ],
        "target_priority": [
            "LOW", "CRITICAL", None,
            "MEDIUM", "HIGH", "HIGH",
        ],
        "is_synthetic": [
            True, True, True,
            True, True, False,
        ],
    })


@pytest.fixture
def features(logs):

    labels = build_priority_labels(logs)

    dataset = labels[
        [
            "service_id",
            "window_start",
            "is_synthetic",
        ]
    ].copy()

    dataset["window_end"] = (
        dataset["window_start"]
        + pd.Timedelta(minutes=5)
    )

    dataset["is_anomaly"] = True

    for column in FEATURE_COLUMNS:
        dataset[column] = 0.0

    return dataset


def test_priority_rank():

    assert PRIORITY_RANK == {
        "LOW": 1,
        "MEDIUM": 2,
        "HIGH": 3,
        "CRITICAL": 4,
    }


def test_maximum_priority(logs):

    labels = build_priority_labels(logs)

    row = labels.loc[
        (labels["service_id"] == 1)
        & labels["is_synthetic"]
        & (
            labels["window_start"]
            == pd.Timestamp(
                "2026-12-01T10:00:00Z"
            )
        )
    ].iloc[0]

    assert row["target_priority"] == "CRITICAL"

    assert row["anomalous_log_count"] == 2


def test_normal_logs_excluded(logs):

    labels = build_priority_labels(logs)

    assert (
        labels["anomalous_log_count"].sum()
        == 5
    )


def test_service_separation(logs):

    labels = build_priority_labels(logs)

    assert set(labels["service_id"]) == {1, 2}

    service_two = labels.loc[
        labels["service_id"] == 2
    ]

    assert len(service_two) == 1

    assert (
        service_two.iloc[0]["target_priority"]
        == "HIGH"
    )


def test_synthetic_separation(logs):

    labels = build_priority_labels(logs)

    assert len(labels) == 4

    real = labels.loc[
        ~labels["is_synthetic"]
    ]

    assert len(real) == 1

    assert (
        real.iloc[0]["target_priority"]
        == "HIGH"
    )


def test_window_boundaries(logs):

    labels = build_priority_labels(logs)

    assert set(labels["window_start"]) == {
        pd.Timestamp("2026-12-01T10:00:00Z"),
        pd.Timestamp("2026-12-01T10:05:00Z"),
    }


def test_missing_log_column(logs):

    with pytest.raises(ValueError):

        build_priority_labels(
            logs.drop(columns="service_id")
        )


@pytest.mark.parametrize(
    "priority",
    ["UNKNOWN", "NORMAL", None],
)
def test_invalid_priority(logs, priority):

    logs.loc[0, "target_priority"] = priority

    with pytest.raises(ValueError):

        build_priority_labels(logs)


def test_no_anomalies(logs):

    logs["is_anomaly"] = False

    with pytest.raises(ValueError):

        build_priority_labels(logs)


def test_invalid_anomaly_type(logs):

    logs["is_anomaly"] = (
        logs["is_anomaly"].astype(str)
    )

    with pytest.raises(ValueError):

        build_priority_labels(logs)


def test_invalid_synthetic_type(logs):

    logs["is_synthetic"] = (
        logs["is_synthetic"].astype(str)
    )

    with pytest.raises(ValueError):

        build_priority_labels(logs)


def test_missing_timestamp(logs):

    logs.loc[0, "logged_at"] = pd.NaT

    with pytest.raises(ValueError):

        build_priority_labels(logs)


def test_missing_service(logs):

    logs.loc[0, "service_id"] = None

    with pytest.raises(ValueError):

        build_priority_labels(logs)


def test_priority_dataset_join(logs, features):

    labels = build_priority_labels(logs)

    dataset = build_priority_dataset(
        features,
        labels,
    )

    assert len(dataset) == 4

    assert dataset["target_priority"].notna().all()

    assert dataset[FEATURE_COLUMNS].shape == (4, 14)

    assert set(dataset["target_priority"]) == {
        "MEDIUM",
        "HIGH",
        "CRITICAL",
    }


def test_missing_feature(logs, features):

    labels = build_priority_labels(logs)

    features = features.drop(
        columns=FEATURE_COLUMNS[0]
    )

    with pytest.raises(ValueError):

        build_priority_dataset(features, labels)


def test_duplicate_feature_windows(logs, features):

    labels = build_priority_labels(logs)

    features = pd.concat(
        [features, features.iloc[[0]]],
        ignore_index=True,
    )

    with pytest.raises(ValueError):

        build_priority_dataset(features, labels)


def test_duplicate_labels(logs, features):

    labels = build_priority_labels(logs)

    labels = pd.concat(
        [labels, labels.iloc[[0]]],
        ignore_index=True,
    )

    with pytest.raises(ValueError):

        build_priority_dataset(features, labels)


def test_missing_window_label(logs, features):

    labels = build_priority_labels(logs)

    labels = labels.iloc[1:].copy()

    with pytest.raises(ValueError):

        build_priority_dataset(features, labels)


def test_no_anomalous_features(logs, features):

    labels = build_priority_labels(logs)

    features["is_anomaly"] = False

    with pytest.raises(ValueError):

        build_priority_dataset(features, labels)


def test_normal_windows_excluded(logs, features):

    labels = build_priority_labels(logs)

    normal = features.iloc[[0]].copy()

    normal["is_anomaly"] = False

    normal["window_start"] += pd.Timedelta(days=1)

    normal["window_end"] += pd.Timedelta(days=1)

    extended = pd.concat(
        [features, normal],
        ignore_index=True,
    )

    dataset = build_priority_dataset(
        extended,
        labels,
    )

    assert len(dataset) == 4

    assert dataset["is_anomaly"].all()

