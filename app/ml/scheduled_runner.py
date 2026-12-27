"""Scheduled Kubernetes ML processing."""

import argparse
import json
import os
from datetime import datetime, timedelta, timezone

import psycopg

from app.ml.execution_repository import (
    PIPELINE_VERSION,
    latest_completed_window,
    validate_window,
    reserve_execution,
    finish_success,
    finish_failure,
)
from app.ml.kubernetes_collector import (
    KubernetesCollector,
    VALID_SOURCES,
)
from app.ml.service_repository import resolve_targets
from app.ml.worker import MLWorker
from app.ml.ticket_pilot import ticket_options
from app.ml.safe_paths import CONFIG_ROOT, approved_file


def load_config(path, *, root=None):
    path = approved_file(
        path, root=CONFIG_ROOT if root is None else root, suffix=".json"
    )
    config = json.loads(
        path.read_text(encoding="utf-8-sig")
    )

    namespace = config["namespace"]
    targets = config["targets"]

    if not isinstance(namespace, str) or not namespace.strip():
        raise ValueError("Invalid namespace")

    if not isinstance(targets, list) or not targets:
        raise ValueError("At least one target is required")

    seen = set()

    for target in targets:

        if target["source"] not in VALID_SOURCES:
            raise ValueError("Invalid target source")

        if (
            not isinstance(target.get("service_name"), str)
            or not target["service_name"].strip()
        ):
            raise ValueError("Invalid service name")

        for field in ("selector", "container"):

            if (
                not isinstance(target[field], str)
                or not target[field].strip()
            ):
                raise ValueError(
                    f"Invalid target field: {field}"
                )

        identity = (
            target["selector"],
            target["container"],
        )

        if identity in seen:
            raise ValueError("Duplicate collection target")

        seen.add(identity)

    return config


def execute_window(
    connection,
    collector,
    worker,
    targets,
    window_start,
    window_end,
    *,
    is_synthetic=False,
    pipeline_version=PIPELINE_VERSION,
    dry_run=False,
):
    validate_window(window_start, window_end)

    if connection.autocommit:
        raise ValueError(
            "Autocommit must be disabled"
        )

    options = ticket_options()
    report = {
        "pipeline_version": pipeline_version,
        "window_start": window_start.isoformat(),
        "window_end": window_end.isoformat(),
        "is_synthetic": is_synthetic,
        "dry_run": dry_run,
        "automatic_ticket_creation": options["create_tickets"],
        "database_committed": False,
    }

    try:
        reservation = reserve_execution(
            connection,
            window_start,
            window_end,
            is_synthetic=is_synthetic,
            pipeline_version=pipeline_version,
        )

        report.update(reservation)

        if reservation["status"] != "RESERVED":
            connection.rollback()
            return report

        execution_id = reservation["execution_id"]

        try:
            # Nested transaction creates a savepoint.
            with connection.transaction():

                collection = collector.collect(
                    targets,
                    window_start,
                    window_end,
                )

                records = collection["records"]

                if any(
                    record["is_synthetic"] is not is_synthetic
                    for record in records
                ):
                    raise ValueError(
                        "Unexpected log provenance"
                    )

                result = worker.process(
                    connection,
                    records,
                    **options,
                )

                rejected = collection["rejected_logs"]

                result["received_logs"] += rejected
                result["rejected_logs"] += rejected

                finish_success(
                    connection,
                    execution_id,
                    result,
                )

                report["status"] = "SUCCESS"
                report["result"] = result

        except Exception as error:

            # Processing writes have been rolled back.
            # Keep only a sanitized failure description.
            error_type = type(error).__name__

            finish_failure(
                connection,
                execution_id,
                f"ML processing failed: {error_type}",
            )

            report["status"] = "FAILED"
            report["error_type"] = error_type

        if dry_run:
            connection.rollback()

        else:
            connection.commit()
            report["database_committed"] = True

        return report

    except Exception:
        connection.rollback()
        raise


def parse_window_end(value):

    parsed = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if parsed.tzinfo is None:
        raise ValueError("Timezone required")

    return parsed.astimezone(timezone.utc)


def main():

    parser = argparse.ArgumentParser(
        description="CloudGuard scheduled ML runner"
    )

    parser.add_argument(
        "--config",
        default=os.getenv(
            "ML_CONFIG_PATH",
            str(CONFIG_ROOT / "targets.json"),
        ),
    )

    parser.add_argument(
        "--model-dir",
        default=os.getenv(
            "ML_MODEL_DIR",
            "models",
        ),
    )

    parser.add_argument(
        "--delay-seconds",
        type=int,
        default=60,
    )

    parser.add_argument(
        "--window-end",
        help="Explicit UTC window end for manual replay",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Rollback database changes after processing",
    )

    args = parser.parse_args()

    database_url = os.getenv("ML_DATABASE_URL")

    if not database_url:
        parser.error("ML_DATABASE_URL is required")

    if args.delay_seconds < 0:
        parser.error("Delay must be non-negative")

    config = load_config(args.config)

    latest_start, latest_end = latest_completed_window(
        delay_seconds=args.delay_seconds,
    )

    if args.window_end:

        window_end = parse_window_end(
            args.window_end
        )

        window_start = window_end - timedelta(
            minutes=5
        )

        validate_window(
            window_start,
            window_end,
        )

        if window_end > latest_end:
            parser.error("Window is not ready")

    else:
        window_start = latest_start
        window_end = latest_end

    collector = KubernetesCollector(
        namespace=config["namespace"],
    )

    worker = MLWorker(
        model_dir=args.model_dir,
    )

    with psycopg.connect(
        database_url,
        connect_timeout=10,
    ) as connection:

        # Resolve technical service IDs dynamically.
        targets = resolve_targets(
            connection,
            config["targets"],
        )

        # Close the service lookup transaction before
        # starting the ML execution transaction.
        connection.rollback()

        report = execute_window(
            connection,
            collector,
            worker,
            targets,
            window_start,
            window_end,
            dry_run=args.dry_run,
        )

    print(json.dumps(report, indent=2))

    return 1 if report["status"] == "FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
