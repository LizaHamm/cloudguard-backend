
"""Generation du dataset independant CloudGuard."""

from datetime import datetime, timezone
from pathlib import Path

from scripts import generate_ml_data


def main():

    generate_ml_data.SEED = 2027

    generate_ml_data.START = datetime(
        2026, 12, 8,
        tzinfo=timezone.utc,
    )

    generate_ml_data.OUTPUT = Path(
        "data/ml/holdout_logs.csv"
    )

    generate_ml_data.main()


if __name__ == "__main__":
    main()
