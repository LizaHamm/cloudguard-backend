
"""Visualisation des resultats de classification CloudGuard."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sklearn.metrics import ConfusionMatrixDisplay


DATA_DIR = Path("data/ml")
FIGURE_DIR = DATA_DIR / "figures"

PRIORITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]

COLORS = [
    "#2563eb",
    "#16a34a",
    "#d97706",
    "#dc2626",
]


def save_figure(fig, filename):

    FIGURE_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    output = FIGURE_DIR / filename

    fig.tight_layout()

    fig.savefig(
        output,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    print("Saved:", output)


def plot_model_comparison():

    data = pd.read_csv(
        DATA_DIR / "priority_model_comparison.csv"
    )

    fig, ax = plt.subplots(figsize=(11, 6))

    positions = np.arange(len(data))
    width = 0.25

    for index, metric in enumerate([
        "accuracy",
        "macro_f1",
        "critical_recall",
    ]):

        bars = ax.bar(
            positions + (index - 1) * width,
            data[metric] * 100,
            width,
            label=metric,
            color=COLORS[index],
        )

        ax.bar_label(
            bars,
            fmt="%.1f",
            fontsize=8,
        )

    ax.set_xticks(
        positions,
        data["model"],
        rotation=12,
    )

    ax.set_ylim(0, 115)
    ax.set_ylabel("Performance (%)")
    ax.set_title("Priority classification - Model comparison")
    ax.legend()
    ax.grid(axis="y", alpha=0.2)

    save_figure(
        fig,
        "10_priority_model_comparison.png",
    )


def plot_priority_confusion():

    metrics = json.loads(
        (
            DATA_DIR / "priority_final_metrics.json"
        ).read_text(encoding="utf-8")
    )

    fig, axes = plt.subplots(
        1, 3,
        figsize=(16, 5),
    )

    for ax, name in zip(
        axes,
        ["validation", "test", "holdout"],
    ):

        matrix = np.asarray(
            metrics[name]["confusion_matrix"]
        )

        display = ConfusionMatrixDisplay(
            confusion_matrix=matrix,
            display_labels=PRIORITIES,
        )

        display.plot(
            ax=ax,
            cmap="Blues",
            colorbar=False,
            values_format="d",
            xticks_rotation=30,
        )

        ax.set_title(name.capitalize())

    fig.suptitle(
        "Logistic Regression - Confusion matrices"
    )

    save_figure(
        fig,
        "11_priority_confusion_matrices.png",
    )


def plot_confidence():

    data = pd.read_csv(
        DATA_DIR / "priority_confidence_analysis.csv"
    )

    fig, ax = plt.subplots(figsize=(10, 6))

    for index, name in enumerate([
        "validation",
        "test",
        "holdout",
    ]):

        subset = data.loc[
            data["dataset"] == name
        ]

        ax.plot(
            subset["threshold"] * 100,
            subset["coverage"] * 100,
            marker="o",
            label=name.capitalize(),
            color=COLORS[index],
        )

    ax.axvline(
        80,
        linestyle="--",
        color="#dc2626",
        label="Provisional threshold",
    )

    ax.set_xlabel("Confidence threshold (%)")
    ax.set_ylabel("Accepted predictions (%)")
    ax.set_ylim(0, 105)
    ax.set_title("Confidence threshold and prediction coverage")
    ax.legend()
    ax.grid(alpha=0.25)

    save_figure(
        fig,
        "12_priority_confidence_coverage.png",
    )


def plot_combined_confusion():

    matrix = pd.read_csv(
        DATA_DIR / "combined_confusion_matrix.csv",
        index_col=0,
    )

    order = ["NORMAL"] + PRIORITIES

    matrix = matrix.reindex(
        index=order,
        columns=order,
    )

    fig, ax = plt.subplots(figsize=(9, 7))

    display = ConfusionMatrixDisplay(
        confusion_matrix=matrix.to_numpy(),
        display_labels=order,
    )

    display.plot(
        ax=ax,
        cmap="Blues",
        values_format="d",
        xticks_rotation=30,
    )

    ax.set_title(
        "End-to-end ML pipeline - Confusion matrix"
    )

    save_figure(
        fig,
        "13_combined_confusion_matrix.png",
    )


def plot_combined_recall():

    data = pd.read_csv(
        DATA_DIR / "combined_predictions.csv"
    )

    actual = []
    correct = []

    for priority in PRIORITIES:

        subset = data.loc[
            data["actual_priority"] == priority
        ]

        actual.append(len(subset))

        correct.append(
            int(
                (
                    subset["predicted_priority"]
                    == priority
                ).sum()
            )
        )

    actual = np.asarray(actual)
    correct = np.asarray(correct)

    missed = actual - correct

    fig, ax = plt.subplots(figsize=(10, 6))

    detected_bars = ax.bar(
        PRIORITIES,
        correct,
        color="#16a34a",
        label="Detected and correctly classified",
    )

    missed_bars = ax.bar(
        PRIORITIES,
        missed,
        bottom=correct,
        color="#dc2626",
        label="Missed or incorrectly classified",
    )

    ax.bar_label(
        detected_bars,
        label_type="center",
        color="white",
    )

    ax.bar_label(
        missed_bars,
        labels=[
            str(value) if value else ""
            for value in missed
        ],
        label_type="center",
        color="white",
    )

    ax.set_ylabel("Number of anomalous windows")
    ax.set_title("End-to-end detection by priority")
    ax.legend()
    ax.grid(axis="y", alpha=0.2)

    save_figure(
        fig,
        "14_combined_priority_recall.png",
    )


def plot_ticket_candidates():

    metrics = json.loads(
        (
            DATA_DIR / "combined_metrics.json"
        ).read_text(encoding="utf-8")
    )

    candidates = metrics["ticket_candidates"]

    false_candidates = metrics[
        "false_ticket_candidates"
    ]

    true_candidates = (
        candidates - false_candidates
    )

    fig, ax = plt.subplots(figsize=(8, 6))

    ax.pie(
        [true_candidates, false_candidates],
        labels=[
            f"True candidates ({true_candidates})",
            f"False candidates ({false_candidates})",
        ],
        colors=["#16a34a", "#dc2626"],
        autopct="%1.2f%%",
        startangle=90,
        wedgeprops={
            "width": 0.45,
            "edgecolor": "white",
        },
    )

    ax.text(
        0,
        0,
        str(candidates),
        ha="center",
        va="center",
        fontsize=26,
        fontweight="bold",
    )

    ax.set_title(
        "Simulated ticket candidates - Synthetic holdout"
    )

    save_figure(
        fig,
        "15_ticket_candidate_quality.png",
    )


def main():

    print("CloudGuard priority evaluation figures")

    plot_model_comparison()
    plot_priority_confusion()
    plot_confidence()
    plot_combined_confusion()
    plot_combined_recall()
    plot_ticket_candidates()

    print("\nFigures generated: 6")
    print("Models modified: NO")
    print("Database modified: NO")
    print("Figure generation completed")


if __name__ == "__main__":
    main()
