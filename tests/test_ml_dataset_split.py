
import pandas as pd
import pytest

from app.ml.dataset_split import (
    get_episode_ids,
    collect_episode_ids,
    split_dataset,
)


def make_dataset():

    rows = []

    timestamps = pd.date_range(
        "2026-12-01",
        periods=100,
        freq="5min",
        tz="UTC",
    )

    for i, timestamp in enumerate(timestamps):

        for service_id in [1, 2]:

            anomaly = i % 5 == 0

            rows.append({
                "window_start": timestamp,
                "service_id": service_id,
                "is_anomaly": anomaly,
                "anomaly_episode_ids": (
                    f"episode-{i}-{service_id}"
                    if anomaly else ""
                ),
            })

    return pd.DataFrame(rows)


def test_empty_episode_ids():

    assert get_episode_ids(None) == set()
    assert get_episode_ids("") == set()
    assert get_episode_ids(float("nan")) == set()


def test_multiple_episode_ids():

    assert get_episode_ids(
        "episode-1|episode-2"
    ) == {"episode-1", "episode-2"}


def test_chronological_split():

    splits, removed = split_dataset(
        make_dataset()
    )

    assert len(splits["train"]) == 140
    assert len(splits["validation"]) == 30
    assert len(splits["test"]) == 30
    assert removed == 0

    assert (
        splits["train"]["window_start"].max()
        < splits["validation"]["window_start"].min()
    )

    assert (
        splits["validation"]["window_start"].max()
        < splits["test"]["window_start"].min()
    )


def test_no_episode_overlap():

    splits, _ = split_dataset(make_dataset())

    train = collect_episode_ids(splits["train"])
    val = collect_episode_ids(splits["validation"])
    test = collect_episode_ids(splits["test"])

    assert train.isdisjoint(val)
    assert train.isdisjoint(test)
    assert val.isdisjoint(test)


def test_cross_boundary_episode_removed():

    dataset = make_dataset()

    dataset.loc[
        [138, 140],
        "anomaly_episode_ids"
    ] = "cross-boundary"

    dataset.loc[
        [138, 140],
        "is_anomaly"
    ] = True

    splits, removed = split_dataset(dataset)

    assert removed == 2

    for subset in splits.values():

        assert "cross-boundary" not in (
            collect_episode_ids(subset)
        )

    assert sum(
        len(part) for part in splits.values()
    ) == len(dataset) - 2


def test_same_timestamp_same_split():

    splits, _ = split_dataset(make_dataset())

    timestamps = {
        name: set(part["window_start"])
        for name, part in splits.items()
    }

    assert timestamps["train"].isdisjoint(
        timestamps["validation"]
    )

    assert timestamps["train"].isdisjoint(
        timestamps["test"]
    )

    assert timestamps["validation"].isdisjoint(
        timestamps["test"]
    )


@pytest.mark.parametrize(
    "train_ratio,val_ratio",
    [
        (0, 0.15),
        (0.9, 0.2),
        (-0.1, 0.15),
        (0.7, 0),
    ],
)
def test_invalid_ratios(train_ratio, val_ratio):

    with pytest.raises(ValueError):

        split_dataset(
            make_dataset(),
            train_ratio,
            val_ratio,
        )


def test_empty_dataset():

    with pytest.raises(ValueError):
        split_dataset(pd.DataFrame())


def test_missing_anomaly_class():

    dataset = make_dataset()
    dataset["is_anomaly"] = False

    with pytest.raises(ValueError):
        split_dataset(dataset)


def test_invalid_labels():

    dataset = make_dataset()

    dataset["is_anomaly"] = (
        dataset["is_anomaly"].astype(str)
    )

    with pytest.raises(ValueError):
        split_dataset(dataset)


def test_missing_timestamp():

    dataset = make_dataset()
    dataset.loc[0, "window_start"] = pd.NaT

    with pytest.raises(ValueError):
        split_dataset(dataset)
