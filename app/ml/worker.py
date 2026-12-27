
"""CloudGuard batch ML processing worker."""

from dataclasses import dataclass, asdict

import pandas as pd

from app.ml.parser import parse_log
from app.ml.collector import insert_log
from app.ml.features import build_features
from app.ml.inference_pipeline import InferencePipeline
from app.ml.correlation import correlation_for_log
from app.ml.ticket_pilot import ticket_creation_allowed
from app.ml.technician_repository import recommend_for_service
from app.ml.prediction_repository import (
    persist_prediction,
    create_incident_from_prediction,
)


@dataclass
class WorkerResult:
    received_logs: int = 0
    rejected_logs: int = 0
    inserted_logs: int = 0
    duplicate_logs: int = 0
    analyzed_windows: int = 0
    normal_windows: int = 0
    suspect_windows: int = 0
    anomaly_windows: int = 0
    inserted_predictions: int = 0
    duplicate_predictions: int = 0
    manual_reviews: int = 0
    ticket_candidates: int = 0
    blocked_tickets: int = 0
    linked_incidents: int = 0


def store_log(connection, log):

    log_id = insert_log(connection, log)

    if log_id is not None:
        return log_id, True

    row = connection.execute(
        """
        SELECT id, service_id, is_synthetic
        FROM public.system_log
        WHERE fingerprint = %s
        """,
        (log["fingerprint"],),
    ).fetchone()

    if row is None:
        raise RuntimeError("Existing log not found")

    if (
        row[1] != log["service_id"]
        or row[2] != log["is_synthetic"]
    ):
        raise ValueError("Log provenance mismatch")

    return row[0], False


def select_representative(logs):

    ranked = []

    severity_rank = {
        "UNKNOWN": 0,
        "DEBUG": 1,
        "INFO": 2,
        "WARNING": 3,
        "ERROR": 4,
        "CRITICAL": 5,
    }

    for log in logs:

        correlation = correlation_for_log(log)

        ranked.append(
            (
                log,
                correlation,
                severity_rank.get(log["severity"], 0),
            )
        )

    ranked.sort(
        key=lambda item: (
            item[1] is None,
            -item[2],
            item[0]["logged_at"],
            item[0]["fingerprint"],
        )
    )

    log, correlation, _ = ranked[0]

    return log, correlation


class MLWorker:

    def __init__(self, model_dir="models"):

        self.pipeline = InferencePipeline(model_dir)

    def process(
        self,
        connection,
        records,
        *,
        create_tickets=False,
        pilot_tickets=False,
    ):

        result = WorkerResult()

        parsed_logs = {}

        for record in records:

            result.received_logs += 1

            try:

                service_id = record["service_id"]
                synthetic = record["is_synthetic"]

                if (
                    not isinstance(service_id, int)
                    or isinstance(service_id, bool)
                    or service_id <= 0
                ):
                    raise ValueError("Invalid service ID")

                if not isinstance(synthetic, bool):
                    raise ValueError("Invalid provenance")

                log = parse_log(
                    record["raw_log"],
                    record["source"],
                    service_id=service_id,
                    is_synthetic=synthetic,
                )

            except (ValueError, KeyError, TypeError):

                result.rejected_logs += 1
                continue

            log_id, inserted = store_log(
                connection,
                log,
            )

            if inserted:
                result.inserted_logs += 1
            else:
                result.duplicate_logs += 1

            log["database_id"] = log_id

            parsed_logs[log["fingerprint"]] = log

        if not parsed_logs:
            return asdict(result)

        groups = {}

        for log in parsed_logs.values():

            key = (
                log["service_id"],
                pd.Timestamp(log["logged_at"]).floor("5min"),
                log["is_synthetic"],
            )

            groups.setdefault(key, []).append(log)

        features = build_features(
            pd.DataFrame(parsed_logs.values()),
            include_labels=False,
        )

        predictions = self.pipeline.predict(features)

        for _, prediction in predictions.iterrows():

            result.analyzed_windows += 1

            service_id = int(prediction["service_id"])

            start = pd.Timestamp(
                prediction["window_start"]
            )

            end = pd.Timestamp(
                prediction["window_end"]
            )

            synthetic = bool(prediction["is_synthetic"])

            decision = prediction["decision"]
            action = prediction["action"]

            if decision == "NORMAL":
                result.normal_windows += 1

            elif decision == "SUSPECT":
                result.suspect_windows += 1

            else:
                result.anomaly_windows += 1

            representative, correlation = (
                select_representative(
                    groups[(service_id, start, synthetic)]
                )
            )

            flagged = decision != "NORMAL"

            priority = (
                prediction["predicted_priority"]
                if flagged else None
            )

            confidence = (
                float(prediction["confidence"])
                if flagged else None
            )

            technician_id = None

            if action == "TICKET_CANDIDATE":

                result.ticket_candidates += 1

                if correlation is not None:

                    recommendation = recommend_for_service(
                        connection,
                        service_id,
                        priority,
                    )

                    if recommendation is not None:
                        technician_id = (
                            recommendation.technician_id
                        )

            prediction_id, inserted = persist_prediction(
                connection,
                log_id=representative["database_id"],
                model_name="CloudGuardMLPipeline",
                model_version="1.0.0-policy2.0.0",
                is_anomaly=flagged,
                anomaly_score=float(
                    prediction["anomaly_score"]
                ),
                predicted_priority=priority,
                confidence=confidence,
                recommended_technician_id=technician_id,
                window_start=start.to_pydatetime(),
                window_end=end.to_pydatetime(),
                correlation_key=(
                    correlation if flagged else None
                ),
            )

            if inserted:
                result.inserted_predictions += 1
            else:
                result.duplicate_predictions += 1

            if action == "NO_ACTION":
                continue

            if (
                action == "MANUAL_REVIEW"
                or correlation is None
            ):
                result.manual_reviews += 1
                continue

            allowed = ticket_creation_allowed(
                create_tickets=create_tickets,
                production_enabled=self.pipeline.automatic_ticket_creation_enabled,
                pilot_tickets=pilot_tickets,
                synthetic=synthetic,
                inserted=inserted,
                technician_id=technician_id,
                linked_incidents=result.linked_incidents,
            )

            if not allowed:

                result.blocked_tickets += 1
                continue

            title = (
                f"ML - {priority} - "
                f"Service {service_id}"
            )

            description = (
                f"Anomaly detected by CloudGuard ML. "
                f"Source: {representative['source']}. "
                f"Window: {start.isoformat()}. "
                f"Anomaly score: "
                f"{prediction['anomaly_score']:.4f}. "
                f"Priority confidence: "
                f"{confidence:.4f}."
            )

            create_incident_from_prediction(
                connection,
                prediction_id,
                title,
                description,
                enabled=True,
            )

            result.linked_incidents += 1

        return asdict(result)
