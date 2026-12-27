
"""Separation chronologique sans fuite entre episodes."""

import pandas as pd


def get_episode_ids(value):

    if pd.isna(value) or not str(value).strip():
        return set()

    return set(str(value).split("|"))


def collect_episode_ids(dataset):

    episodes = set()

    for value in dataset["anomaly_episode_ids"]:
        episodes.update(get_episode_ids(value))

    return episodes


def split_dataset(
    dataset,
    train_ratio=0.70,
    validation_ratio=0.15,
):

    if not (
        0 < train_ratio < 1
        and 0 < validation_ratio < 1
        and train_ratio + validation_ratio < 1
    ):
        raise ValueError("Invalid split ratios")

    data = dataset.copy()

    if data.empty:
        raise ValueError("Empty dataset")

    data["window_start"] = pd.to_datetime(
        data["window_start"],
        utc=True,
    )

    if data["window_start"].isna().any():
        raise ValueError("Missing window timestamp")

    if not pd.api.types.is_bool_dtype(data["is_anomaly"]):
        raise ValueError("Invalid anomaly labels")

    data = data.sort_values(
        ["window_start", "service_id"]
    ).reset_index(drop=True)

    timestamps = (
        data["window_start"]
        .drop_duplicates()
        .sort_values()
        .reset_index(drop=True)
    )

    if len(timestamps) < 3:
        raise ValueError("Not enough timestamps")

    train_index = int(
        len(timestamps) * train_ratio
    )

    validation_index = int(
        len(timestamps)
        * (train_ratio + validation_ratio)
    )

    if not (
        0 < train_index
        < validation_index
        < len(timestamps)
    ):
        raise ValueError("Invalid temporal boundaries")

    train_boundary = timestamps.iloc[train_index]

    validation_boundary = timestamps.iloc[
        validation_index
    ]

    train = data[
        data["window_start"] < train_boundary
    ].copy()

    validation = data[
        (data["window_start"] >= train_boundary)
        & (
            data["window_start"]
            < validation_boundary
        )
    ].copy()

    test = data[
        data["window_start"] >= validation_boundary
    ].copy()

    train_episodes = collect_episode_ids(train)
    validation_episodes = collect_episode_ids(validation)
    test_episodes = collect_episode_ids(test)

    overlapping_episodes = (
        (train_episodes & validation_episodes)
        | (train_episodes & test_episodes)
        | (validation_episodes & test_episodes)
    )

    splits = {
        "train": train,
        "validation": validation,
        "test": test,
    }

    removed_windows = 0

    for name, subset in splits.items():

        contaminated = subset[
            "anomaly_episode_ids"
        ].apply(
            lambda value: bool(
                get_episode_ids(value)
                & overlapping_episodes
            )
        )

        removed_windows += int(contaminated.sum())

        splits[name] = subset.loc[
            ~contaminated
        ].reset_index(drop=True)

        if splits[name].empty:
            raise ValueError(f"Empty split: {name}")

        if splits[name]["is_anomaly"].nunique() != 2:
            raise ValueError(
                f"Missing class in split: {name}"
            )

    train_episodes = collect_episode_ids(
        splits["train"]
    )

    validation_episodes = collect_episode_ids(
        splits["validation"]
    )

    test_episodes = collect_episode_ids(
        splits["test"]
    )

    assert not train_episodes & validation_episodes
    assert not train_episodes & test_episodes
    assert not validation_episodes & test_episodes

    assert (
        splits["train"]["window_start"].max()
        < splits["validation"]["window_start"].min()
    )

    assert (
        splits["validation"]["window_start"].max()
        < splits["test"]["window_start"].min()
    )

    assert (
        sum(len(part) for part in splits.values())
        + removed_windows
        == len(data)
    )

    return splits, removed_windows
