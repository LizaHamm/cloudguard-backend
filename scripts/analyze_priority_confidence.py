
"""Analyse de la confiance du classificateur CloudGuard."""

from pathlib import Path

import pandas as pd


DATA_DIR = Path("data/ml")

THRESHOLDS = [0.50, 0.60, 0.70, 0.80, 0.90, 0.95]


def analyze_dataset(name):

    data = pd.read_csv(
        DATA_DIR / f"priority_{name}_predictions.csv"
    )

    print(f"\n--- {name.upper()} ---")

    print("Total windows:", len(data))

    print("\nConfidence statistics:")

    print(
        data["confidence"]
        .describe()
        .round(4)
    )

    print("\nConfidence by predicted priority:")

    print(
        data.groupby("predicted_priority")[
            "confidence"
        ].agg(
            ["count", "mean", "min", "max"]
        ).round(4)
    )

    errors = data.loc[
        data["actual_priority"]
        != data["predicted_priority"]
    ]

    print("\nClassification errors:", len(errors))

    if not errors.empty:

        columns = [
            "service_id",
            "window_start",
            "actual_priority",
            "predicted_priority",
            "confidence",
            "probability_low",
            "probability_medium",
            "probability_high",
            "probability_critical",
        ]

        print(
            errors[columns].to_string(index=False)
        )

    rows = []

    for threshold in THRESHOLDS:

        accepted = data.loc[
            data["confidence"] >= threshold
        ]

        rejected = data.loc[
            data["confidence"] < threshold
        ]

        correct = (
            accepted["actual_priority"]
            == accepted["predicted_priority"]
        )

        critical_errors = (
            (accepted["actual_priority"] == "CRITICAL")
            & (accepted["predicted_priority"] != "CRITICAL")
        ).sum()

        rows.append({
            "dataset": name,
            "threshold": threshold,
            "accepted": len(accepted),
            "manual_review": len(rejected),
            "coverage": len(accepted) / len(data),
            "accepted_accuracy": (
                float(correct.mean())
                if len(accepted)
                else None
            ),
            "accepted_errors": int(
                (~correct).sum()
            ),
            "accepted_critical_errors": int(
                critical_errors
            ),
        })

    table = pd.DataFrame(rows)

    print("\nConfidence threshold analysis:")

    print(
        table.drop(columns="dataset")
        .to_string(
            index=False,
            float_format=lambda x: f"{x:.4f}",
        )
    )

    return table


def main():

    print("CloudGuard priority confidence analysis")

    tables = [
        analyze_dataset(name)
        for name in [
            "validation",
            "test",
            "holdout",
        ]
    ]

    results = pd.concat(
        tables,
        ignore_index=True,
    )

    output = (
        DATA_DIR
        / "priority_confidence_analysis.csv"
    )

    results.to_csv(output, index=False)

    print("\nSaved:", output)

    print("Probability calibration: NOT PERFORMED")
    print("Confidence threshold selected: NO")
    print("Model modified: NO")
    print("Automatic ticket creation: DISABLED")

    print("\nConfidence analysis completed")


if __name__ == "__main__":
    main()
