import argparse
import csv
import json
import os
from dataclasses import asdict, is_dataclass

import psycopg

from app.ml.worker import MLWorker
from app.ml.safe_paths import DATA_ROOT, approved_file


def parse_boolean(value):
    normalized = str(value).strip().lower()

    if normalized in {"true", "1"}:
        return True

    if normalized in {"false", "0"}:
        return False

    raise ValueError(f"Invalid boolean value: {value}")


def load_records(input_path, *, root=None):
    records = []

    path = approved_file(
        input_path, root=DATA_ROOT if root is None else root, suffix=".csv"
    )

    with path.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file)

        required = {
            "raw_log",
            "source",
            "service_id",
            "is_synthetic",
        }

        missing = required - set(reader.fieldnames or [])

        if missing:
            raise ValueError(
                f"Missing CSV columns: {sorted(missing)}"
            )

        for row in reader:
            records.append({
                "raw_log": row["raw_log"],
                "source": row["source"],
                "service_id": int(row["service_id"]),
                "is_synthetic": parse_boolean(
                    row["is_synthetic"]
                ),
            })

    if not records:
        raise ValueError("No logs found in input file")

    return records


def main():
    parser = argparse.ArgumentParser(
        description="CloudGuard ML batch runner"
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Path to input CSV logs",
    )

    parser.add_argument(
        "--model-dir",
        default=os.getenv("ML_MODEL_DIR", "models"),
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Rollback database changes after processing",
    )

    args = parser.parse_args()

    database_url = os.environ.get("ML_DATABASE_URL")

    if not database_url:
        parser.error("ML_DATABASE_URL is required")

    records = load_records(args.input)
    worker = MLWorker(model_dir=args.model_dir)

    with psycopg.connect(
        database_url,
        connect_timeout=10,
    ) as connection:
        try:
            result = worker.process(
                connection,
                records,
                create_tickets=False,
            )

            if args.dry_run:
                connection.rollback()
            else:
                connection.commit()

        except Exception:
            connection.rollback()
            raise

    report = {
        "status": "SUCCESS",
        "dry_run": args.dry_run,
        "database_committed": not args.dry_run,
        "automatic_ticket_creation": False,
        "result": asdict(result) if is_dataclass(result) else result,
    }

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
