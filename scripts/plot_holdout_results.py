
"""Visualisation de l'evaluation independante CloudGuard."""

import json
from pathlib import Path

import pandas as pd
import numpy as np

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


DATA_DIR = Path("data/ml")
OUTPUT_DIR = DATA_DIR / "figures"


def save_figure(fig, filename):

    fig.tight_layout()

    output = OUTPUT_DIR / filename

    fig.savefig(
        output,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    print("Saved:", output)


def plot_decision_matrix(results):

    matrix = pd.crosstab(
        results["is_anomaly"],
        results["decision"],
    ).reindex(
        index=[False, True],
        columns=["NORMAL", "SUSPECT", "ANOMALY"],
        fill_value=0,
    )

    fig, ax = plt.subplots(figsize=(8, 4))

    image = ax.imshow(
        matrix.to_numpy(),
        cmap="Blues",
        aspect="auto",
    )

    ax.set_xticks(
        range(3),
        matrix.columns,
    )

    ax.set_yticks(
        range(2),
        ["Normal", "Anomalie"],
    )

    for i in range(2):

        for j in range(3):

            value = matrix.iloc[i, j]

            ax.text(
                j, i, str(value),
                ha="center",
                va="center",
                fontsize=14,
                color=(
                    "white"
                    if value > matrix.to_numpy().max() / 2
                    else "black"
                ),
            )

    ax.set_xlabel("Decision du modele")
    ax.set_ylabel("Classe reelle")

    ax.set_title(
        "CloudGuard - Matrice de decision V2"
    )

    fig.colorbar(image, ax=ax)

    save_figure(
        fig,
        "07_holdout_decision_matrix.png",
    )


def plot_metrics_comparison(metrics):

    names = [
        "precision",
        "recall",
        "f1_score",
        "accuracy",
        "false_positive_rate",
    ]

    labels = [
        "Precision",
        "Recall",
        "F1-score",
        "Accuracy",
        "FPR",
    ]

    v1 = [
        metrics["anomaly_v1"][name] * 100
        for name in names
    ]

    v2 = [
        metrics["surveillance_v2"][name] * 100
        for name in names
    ]

    x = np.arange(len(names))

    fig, ax = plt.subplots(figsize=(11, 6))

    bars1 = ax.bar(
        x - 0.18,
        v1,
        width=0.36,
        label="V1 - Anomalie",
    )

    bars2 = ax.bar(
        x + 0.18,
        v2,
        width=0.36,
        label="V2 - Surveillance",
    )

    ax.bar_label(
        bars1,
        fmt="%.1f%%",
        fontsize=9,
        padding=3,
    )

    ax.bar_label(
        bars2,
        fmt="%.1f%%",
        fontsize=9,
        padding=3,
    )

    ax.set_xticks(x, labels)
    ax.set_ylim(0, 110)
    ax.set_ylabel("Pourcentage")

    ax.set_title(
        "CloudGuard - Comparaison V1 et V2"
        " sur le dataset independant"
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.2)

    save_figure(
        fig,
        "08_holdout_metrics_comparison.png",
    )


def plot_anomaly_detection(results):

    anomalies = results.loc[
        results["is_anomaly"]
    ]

    counts = anomalies[
        "decision"
    ].value_counts()

    values = [
        int(counts.get("ANOMALY", 0)),
        int(counts.get("SUSPECT", 0)),
        int(counts.get("NORMAL", 0)),
    ]

    fig, ax = plt.subplots(figsize=(8, 6))

    ax.pie(
        values,
        labels=[
            "Anomalies fortes",
            "Anomalies suspectees",
            "Anomalies manquees",
        ],
        autopct="%1.1f%%",
        startangle=90,
        colors=[
            "#16a34a",
            "#d97706",
            "#dc2626",
        ],
        wedgeprops={"edgecolor": "white"},
    )

    ax.set_title(
        "CloudGuard - Detection des "
        f"{len(anomalies)} fenetres anormales"
    )

    save_figure(
        fig,
        "09_holdout_anomaly_detection.png",
    )


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = pd.read_csv(
        DATA_DIR / "holdout_predictions.csv"
    )

    metrics = json.loads(
        (DATA_DIR / "holdout_metrics.json")
        .read_text(encoding="utf-8")
    )

    plot_decision_matrix(results)

    plot_metrics_comparison(metrics)

    plot_anomaly_detection(results)

    print("\nAll holdout figures generated")


if __name__ == "__main__":
    main()
