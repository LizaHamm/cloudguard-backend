
"""Sauvegarde de la politique de detection V2."""

import json
from pathlib import Path
from datetime import datetime, timezone

import pandas as pd


DATA_DIR = Path("data/ml")
MODEL_DIR = Path("models")


def main():

    comparison = pd.read_csv(
        DATA_DIR / "threshold_comparison.csv"
    ).set_index("strategy")

    metadata = json.loads(
        (MODEL_DIR / "anomaly_metadata.json")
        .read_text(encoding="utf-8")
    )

    suspicion_threshold = float(
        comparison.loc["best_f2", "threshold"]
    )

    anomaly_threshold = float(
        metadata["threshold"]
    )

    if not (
        0 < suspicion_threshold
        < anomaly_threshold <= 1
    ):
        raise ValueError("Invalid detection thresholds")

    policy = {
        "policy_version": "2.0.0",
        "model_name": metadata["model_name"],
        "model_version": metadata["model_version"],
        "suspicion_threshold": suspicion_threshold,
        "anomaly_threshold": anomaly_threshold,
        "suspicion_strategy": "best_f2",
        "anomaly_strategy": "baseline_v1",
        "calibration_dataset": "validation",
        "training_data": "synthetic",
        "automatic_ticket_creation_enabled": False,
        "production_validated": False,
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
    }

    output = MODEL_DIR / "detection_policy_v2.json"

    output.write_text(
        json.dumps(policy, indent=2),
        encoding="utf-8",
    )

    print("CloudGuard detection policy V2")
    print("Model version:", policy["model_version"])
    print("Policy version:", policy["policy_version"])

    print("\nDetection thresholds:")
    print("Suspicion:", suspicion_threshold)
    print("Anomaly:", anomaly_threshold)

    print("\nValidation performance:")
    print(
        "Suspicion recall:",
        comparison.loc["best_f2", "recall"],
    )
    print(
        "Suspicion false positive rate:",
        comparison.loc[
            "best_f2", "false_positive_rate"
        ],
    )

    print("\nAutomatic ticket creation: DISABLED")
    print("Production validated: NO")
    print("Original model preserved: YES")
    print("Saved:", output)


if __name__ == "__main__":
    main()
