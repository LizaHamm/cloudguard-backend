
"""Simulate technician assignment without database writes."""

import json
from pathlib import Path
from dataclasses import asdict

import pandas as pd

from app.ml.technician_recommender import (
    TechnicianProfile,
    rank_technicians,
    recommend_technician,
)


OUTPUT = Path("data/ml")


def build_profiles():

    return [
        TechnicianProfile(
            technician_id=101,
            technician_name="Expert disponible",
            skill_level=5,
            total_tickets=42,
            resolved_tickets=40,
            active_tickets=2,
            critical_active_tickets=0,
            service_resolved_tickets=30,
            avg_resolution_hours=3.0,
        ),
        TechnicianProfile(
            technician_id=102,
            technician_name="Expert surcharge",
            skill_level=5,
            total_tickets=60,
            resolved_tickets=45,
            active_tickets=15,
            critical_active_tickets=4,
            service_resolved_tickets=35,
            avg_resolution_hours=5.0,
        ),
        TechnicianProfile(
            technician_id=103,
            technician_name="Technicien intermediaire",
            skill_level=3,
            total_tickets=20,
            resolved_tickets=19,
            active_tickets=1,
            critical_active_tickets=0,
            service_resolved_tickets=10,
            avg_resolution_hours=8.0,
        ),
        TechnicianProfile(
            technician_id=104,
            technician_name="Nouveau technicien",
            skill_level=2,
            total_tickets=0,
            resolved_tickets=0,
            active_tickets=0,
            critical_active_tickets=0,
            service_resolved_tickets=0,
            avg_resolution_hours=None,
        ),
    ]


def main():

    OUTPUT.mkdir(
        parents=True,
        exist_ok=True,
    )

    profiles = build_profiles()

    rows = []
    selected = {}

    print("CloudGuard technician assignment")
    print("Dataset: SYNTHETIC")
    print("Technicians:", len(profiles))

    for priority in [
        "LOW", "MEDIUM", "HIGH", "CRITICAL"
    ]:

        ranked = rank_technicians(
            profiles,
            priority,
        )

        recommendation = recommend_technician(
            profiles,
            priority,
        )

        selected[priority] = (
            asdict(recommendation)
            if recommendation is not None
            else None
        )

        print(f"\n--- {priority} ---")

        for position, item in enumerate(
            ranked, start=1
        ):

            profile = next(
                profile for profile in profiles
                if profile.technician_id
                == item.technician_id
            )

            eligible = (
                priority != "CRITICAL"
                or (
                    profile.skill_level is not None
                    and profile.skill_level >= 3
                )
            )

            is_selected = (
                recommendation is not None
                and recommendation.technician_id
                == item.technician_id
            )

            rows.append({
                "priority": priority,
                "rank": position,
                "technician_id": item.technician_id,
                "technician_name": item.technician_name,
                "score": item.score,
                "eligible": eligible,
                "selected": is_selected,
                "is_synthetic": True,
                **item.components,
            })

            print(
                f"{position}. "
                f"{item.technician_name}: "
                f"{item.score:.4f} "
                f"| eligible={eligible}"
            )

        print(
            "Recommended:",
            recommendation.technician_name
            if recommendation is not None
            else "MANUAL ASSIGNMENT",
        )

    pd.DataFrame(rows).to_csv(
        OUTPUT / "technician_ranking.csv",
        index=False,
    )

    (OUTPUT / "technician_recommendations.json").write_text(
        json.dumps(selected, indent=4),
        encoding="utf-8",
    )

    print("\nDatabase modified: NO")
    print("Tickets assigned: 0")
    print("Production validated: NO")
    print("Technician simulation completed")


if __name__ == "__main__":
    main()
