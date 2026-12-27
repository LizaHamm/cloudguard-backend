"""Reusable CloudGuard ML inference pipeline."""

import json

import joblib
import numpy as np

from app.ml.safe_paths import MODEL_ROOT, model_directory, model_file
from app.ml.features import FEATURE_COLUMNS
from app.ml.anomaly_detector import anomaly_scores
from app.ml.detection_policy import classify_scores
from app.ml.decision_engine import decide_action
from app.ml.technician_repository import (
    recommend_for_service,
)


class InferencePipeline:

    def __init__(self, model_dir="models"):

        model_directory(model_dir, root=MODEL_ROOT)

        # Never construct an artifact path from user input.
        model_dir = MODEL_ROOT

        self.detector = joblib.load(
            model_file(model_dir, "isolation_forest.joblib")
        )

        self.classifier = joblib.load(
            model_file(model_dir, "priority_classifier.joblib")
        )

        self.policy = json.loads(
            (
                model_file(model_dir, "detection_policy_v2.json")
            ).read_text(encoding="utf-8")
        )

        self.metadata = json.loads(
            (
                model_file(model_dir, "priority_metadata.json")
            ).read_text(encoding="utf-8")
        )

        if self.metadata["feature_columns"] != FEATURE_COLUMNS:
            raise ValueError("Incompatible model features")

        self.automatic_ticket_creation_enabled = (
            self.policy.get(
                "automatic_ticket_creation_enabled"
            ) is True
            and self.metadata.get(
                "automatic_ticket_creation_enabled"
            ) is True
            and self.policy.get(
                "production_validated"
            ) is True
            and self.metadata.get(
                "production_validated"
            ) is True
        )

    def predict(self, features):

        dataset = features.copy()

        if dataset.empty:
            raise ValueError("Empty feature dataset")

        matrix = dataset[FEATURE_COLUMNS].to_numpy(
            dtype=float
        )

        if not np.isfinite(matrix).all():
            raise ValueError("Invalid feature values")

        dataset["anomaly_score"] = anomaly_scores(
            self.detector,
            dataset,
        )

        dataset["decision"] = classify_scores(
            dataset["anomaly_score"].to_numpy(),
            self.policy["suspicion_threshold"],
            self.policy["anomaly_threshold"],
        )

        flagged = dataset["decision"] != "NORMAL"

        dataset["predicted_priority"] = "NORMAL"
        dataset["confidence"] = np.nan

        if flagged.any():

            anomaly_matrix = dataset.loc[
                flagged,
                FEATURE_COLUMNS,
            ].to_numpy(dtype=float)

            dataset.loc[
                flagged,
                "predicted_priority",
            ] = self.classifier.predict(
                anomaly_matrix
            )

            dataset.loc[
                flagged,
                "confidence",
            ] = self.classifier.predict_proba(
                anomaly_matrix
            ).max(axis=1)

        dataset["action"] = [
            decide_action(
                detection=row.decision,
                predicted_priority=row.predicted_priority,
                confidence=(
                    None
                    if row.decision == "NORMAL"
                    else float(row.confidence)
                ),
            )
            for row in dataset.itertuples(index=False)
        ]

        return dataset

    def recommend(self, connection, predictions):

        dataset = predictions.copy()

        dataset["recommended_technician_id"] = None
        dataset["recommended_technician_name"] = None
        dataset["technician_score"] = np.nan

        cache = {}

        for index, row in dataset.iterrows():

            if row["action"] != "TICKET_CANDIDATE":
                continue

            key = (
                int(row["service_id"]),
                row["predicted_priority"],
            )

            if key not in cache:

                cache[key] = recommend_for_service(
                    connection,
                    key[0],
                    key[1],
                )

            recommendation = cache[key]

            if recommendation is None:
                continue

            dataset.at[
                index,
                "recommended_technician_id",
            ] = recommendation.technician_id

            dataset.at[
                index,
                "recommended_technician_name",
            ] = recommendation.technician_name

            dataset.at[
                index,
                "technician_score",
            ] = recommendation.score

        return dataset
