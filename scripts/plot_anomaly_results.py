
"""Visualisation des performances Isolation Forest."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sklearn.metrics import (
    ConfusionMatrixDisplay,
    confusion_matrix,
    roc_curve,
    roc_auc_score,
    precision_recall_curve,
    average_precision_score,
)


DATA_DIR = Path("data/ml")
OUTPUT_DIR = DATA_DIR / "figures"


def save_figure(fig, filename):

    fig.tight_layout()

    path = OUTPUT_DIR / filename

    fig.savefig(
        path,
        dpi=300,
        bbox_inches="tight",
    )

    plt.close(fig)

    print("Saved:", path)


def plot_confusion_matrix(labels, predictions):

    matrix = confusion_matrix(
        labels,
        predictions,
        labels=[False, True],
    )

    fig, ax = plt.subplots(figsize=(7, 6))

    display = ConfusionMatrixDisplay(
        confusion_matrix=matrix,
        display_labels=["Normal", "Anomalie"],
    )

    display.plot(
        ax=ax,
        cmap="Blues",
        colorbar=False,
    )

    ax.set_title(
        "CloudGuard - Matrice de confusion"
    )

    ax.set_xlabel("Prediction")
    ax.set_ylabel("Classe reelle")

    save_figure(fig, "01_confusion_matrix.png")


def plot_roc(labels, scores):

    fpr, tpr, _ = roc_curve(labels, scores)

    auc = roc_auc_score(labels, scores)

    fig, ax = plt.subplots(figsize=(8, 6))

    ax.plot(
        fpr,
        tpr,
        linewidth=2,
        label=f"Isolation Forest (AUC = {auc:.4f})",
    )

    ax.plot(
        [0, 1],
        [0, 1],
        linestyle="--",
        label="Classification aleatoire",
    )

    ax.set_xlabel("Taux de faux positifs")
    ax.set_ylabel("Taux de vrais positifs")
    ax.set_title("CloudGuard - Courbe ROC")
    ax.legend(loc="lower right")
    ax.grid(alpha=0.25)

    save_figure(fig, "02_roc_curve.png")


def plot_precision_recall(labels, scores):

    precision, recall, _ = precision_recall_curve(
        labels,
        scores,
    )

    ap = average_precision_score(labels, scores)

    fig, ax = plt.subplots(figsize=(8, 6))

    ax.plot(
        recall,
        precision,
        linewidth=2,
        label=f"Isolation Forest (AP = {ap:.4f})",
    )

    ax.axhline(
        labels.mean(),
        linestyle="--",
        label="Baseline aleatoire",
    )

    ax.set_xlabel("Rappel")
    ax.set_ylabel("Precision")

    ax.set_title(
        "CloudGuard - Courbe Precision-Recall"
    )

    ax.legend()
    ax.grid(alpha=0.25)

    save_figure(
        fig,
        "03_precision_recall_curve.png",
    )


def plot_score_distribution(labels, scores, threshold):

    fig, ax = plt.subplots(figsize=(9, 6))

    bins = np.linspace(
        scores.min(),
        scores.max(),
        35,
    )

    ax.hist(
        scores[~labels],
        bins=bins,
        alpha=0.65,
        density=True,
        label="Fenetres normales",
    )

    ax.hist(
        scores[labels],
        bins=bins,
        alpha=0.65,
        density=True,
        label="Fenetres anormales",
    )

    ax.axvline(
        threshold,
        linestyle="--",
        linewidth=2,
        label=f"Seuil = {threshold:.5f}",
    )

    ax.set_xlabel("Score d'anomalie")
    ax.set_ylabel("Densite")

    ax.set_title(
        "CloudGuard - Distribution des scores"
    )

    ax.legend()
    ax.grid(alpha=0.25)

    save_figure(
        fig,
        "04_anomaly_score_distribution.png",
    )


def plot_metrics_comparison(metrics):

    names = [
        "accuracy",
        "precision",
        "recall",
        "f1_score",
        "roc_auc",
        "average_precision",
    ]

    labels = [
        "Accuracy",
        "Precision",
        "Recall",
        "F1-score",
        "ROC-AUC",
        "AP",
    ]

    validation = [
        metrics["validation"][name] * 100
        for name in names
    ]

    test = [
        metrics["test"][name] * 100
        for name in names
    ]

    x = np.arange(len(names))
    width = 0.35

    fig, ax = plt.subplots(figsize=(11, 6))

    bars1 = ax.bar(
        x - width / 2,
        validation,
        width,
        label="Validation",
    )

    bars2 = ax.bar(
        x + width / 2,
        test,
        width,
        label="Test",
    )

    ax.bar_label(
        bars1,
        fmt="%.1f",
        fontsize=8,
        padding=3,
    )

    ax.bar_label(
        bars2,
        fmt="%.1f",
        fontsize=8,
        padding=3,
    )

    ax.set_xticks(x, labels)
    ax.set_ylim(0, 110)
    ax.set_ylabel("Performance (%)")

    ax.set_title(
        "CloudGuard - Comparaison des performances"
    )

    ax.legend()
    ax.grid(axis="y", alpha=0.25)

    save_figure(
        fig,
        "05_metrics_comparison.png",
    )


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    results = pd.read_csv(
        DATA_DIR / "anomaly_test_predictions.csv"
    )

    metrics = json.loads(
        (DATA_DIR / "anomaly_metrics.json")
        .read_text(encoding="utf-8")
    )

    metadata = json.loads(
        Path("models/anomaly_metadata.json")
        .read_text(encoding="utf-8")
    )

    labels = results["is_anomaly"].to_numpy(
        dtype=bool
    )

    predictions = results[
        "predicted_anomaly"
    ].to_numpy(dtype=bool)

    scores = results["anomaly_score"].to_numpy(
        dtype=float
    )

    threshold = metadata["threshold"]

    plot_confusion_matrix(labels, predictions)

    plot_roc(labels, scores)

    plot_precision_recall(labels, scores)

    plot_score_distribution(
        labels,
        scores,
        threshold,
    )

    plot_metrics_comparison(metrics)

    print("\nAll evaluation figures generated")
    print("Output directory:", OUTPUT_DIR)


if __name__ == "__main__":
    main()
