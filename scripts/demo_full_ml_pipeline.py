
"""Run complete ML inference in read-only simulation mode."""

import getpass
from pathlib import Path

import pandas as pd
import psycopg

from app.ml.inference_pipeline import InferencePipeline


DATA_DIR = Path("data/ml")


def main():

    features = pd.read_csv(
        DATA_DIR / "holdout_features.csv"
    )

    assert features["is_synthetic"].all()

    pipeline = InferencePipeline()

    predictions = pipeline.predict(features)

    previous = pd.read_csv(
        DATA_DIR / "combined_predictions.csv"
    )

    comparison_columns = [
        "service_id",
        "window_start",
        "window_end",
        "is_synthetic",
        "decision",
        "predicted_priority",
        "confidence",
        "anomaly_score",
        "action",
    ]

    pd.testing.assert_frame_equal(
        predictions[comparison_columns].reset_index(
            drop=True
        ),
        previous[comparison_columns].reset_index(
            drop=True
        ),
        check_dtype=False,
    )

    print("Inference non-regression: OK")

    password = getpass.getpass(
        "Local cloudguard_ml password: "
    )

    with psycopg.connect(
        host="127.0.0.1",
        port=15433,
        dbname="cloudguard",
        user="cloudguard_ml",
        password=password,
        connect_timeout=5,
    ) as connection:

        connection.execute(
            "SET TRANSACTION READ ONLY"
        )

        predictions = pipeline.recommend(
            connection,
            predictions,
        )

        connection.rollback()

    candidates = predictions.loc[
        predictions["action"] == "TICKET_CANDIDATE"
    ].copy()

    candidates["assignment_mode"] = (
        candidates["recommended_technician_id"]
        .notna()
        .map({
            True: "TECHNICIAN_RECOMMENDED",
            False: "MANUAL_ASSIGNMENT",
        })
    )

    print("\n--- COMPLETE ML PIPELINE ---")

    print("Windows:", len(predictions))

    print("\nDetection:")
    print(predictions["decision"].value_counts())

    print("\nActions:")
    print(predictions["action"].value_counts())

    print("\nCandidate priorities:")
    print(
        candidates["predicted_priority"].value_counts()
    )

    print("\nTechnician recommendations:")
    print(candidates["assignment_mode"].value_counts())

    print("\nPriority / assignment:")
    print(
        pd.crosstab(
            candidates["predicted_priority"],
            candidates["assignment_mode"],
        )
    )

    output_columns = [
        "service_id",
        "window_start",
        "window_end",
        "is_synthetic",
        "anomaly_score",
        "decision",
        "predicted_priority",
        "confidence",
        "action",
        "recommended_technician_id",
        "recommended_technician_name",
        "technician_score",
    ]

    predictions[output_columns].to_csv(
        DATA_DIR / "full_pipeline_predictions.csv",
        index=False,
    )

    candidates[
        output_columns + ["assignment_mode"]
    ].to_csv(
        DATA_DIR / "full_pipeline_ticket_candidates.csv",
        index=False,
    )

    assert len(predictions) == 4653
    assert len(candidates) == 89

    critical = candidates.loc[
        candidates["predicted_priority"] == "CRITICAL"
    ]

    assert critical[
        "recommended_technician_id"
    ].isna().all()

    assert not pipeline.automatic_ticket_creation_enabled

    print("\nAutomatic ticket creation: DISABLED")
    print("Database modified: NO")
    print("Tickets created: 0")
    print("Full pipeline simulation completed")


if __name__ == "__main__":
    main()
