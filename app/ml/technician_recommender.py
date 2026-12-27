
"""Explainable technician recommendation for CloudGuard."""

import math
from dataclasses import dataclass

from app.ml.priority_dataset import PRIORITY_RANK


@dataclass(frozen=True)
class TechnicianProfile:

    technician_id: int
    technician_name: str

    skill_level: int | None = None

    total_tickets: int = 0
    resolved_tickets: int = 0
    active_tickets: int = 0
    critical_active_tickets: int = 0

    service_resolved_tickets: int = 0

    avg_resolution_hours: float | None = None


@dataclass(frozen=True)
class TechnicianRecommendation:

    technician_id: int
    technician_name: str
    score: float
    components: dict


def validate_profile(profile):

    if profile.technician_id <= 0:
        raise ValueError("Invalid technician ID")

    if (
        profile.skill_level is not None
        and not 1 <= profile.skill_level <= 5
    ):
        raise ValueError("Invalid skill level")

    counts = [
        profile.total_tickets,
        profile.resolved_tickets,
        profile.active_tickets,
        profile.critical_active_tickets,
        profile.service_resolved_tickets,
    ]

    if any(value < 0 for value in counts):
        raise ValueError("Negative ticket count")

    if (
        profile.resolved_tickets
        + profile.active_tickets
        > profile.total_tickets
    ):
        raise ValueError("Inconsistent ticket counts")

    if (
        profile.critical_active_tickets
        > profile.active_tickets
    ):
        raise ValueError("Invalid critical workload")

    if (
        profile.service_resolved_tickets
        > profile.resolved_tickets
    ):
        raise ValueError("Invalid service experience")

    duration = profile.avg_resolution_hours

    if duration is not None:

        if not math.isfinite(duration) or duration < 0:
            raise ValueError("Invalid resolution duration")


def score_technician(profile, priority):

    validate_profile(profile)

    if priority not in PRIORITY_RANK:
        raise ValueError("Invalid priority")

    skill = (
        profile.skill_level / 5
        if profile.skill_level is not None
        else 0.0
    )

    workload = 1 / (
        1
        + profile.active_tickets
        + 2 * profile.critical_active_tickets
    )

    experience = (
        profile.service_resolved_tickets
        / (profile.service_resolved_tickets + 5)
    )

    # Smoothed resolution rate.
    resolution = (
        profile.resolved_tickets + 1
    ) / (
        profile.total_tickets + 2
    )

    duration = profile.avg_resolution_hours

    speed = (
        1 / (1 + duration / 24)
        if duration is not None
        and profile.resolved_tickets > 0
        else 0.5
    )

    components = {
        "skill": skill,
        "workload": workload,
        "experience": experience,
        "resolution": resolution,
        "speed": speed,
    }

    if priority == "CRITICAL":

        weights = {
            "skill": 0.45,
            "workload": 0.30,
            "experience": 0.10,
            "resolution": 0.10,
            "speed": 0.05,
        }

    else:

        weights = {
            "skill": 0.35,
            "workload": 0.30,
            "experience": 0.15,
            "resolution": 0.10,
            "speed": 0.10,
        }

    score = sum(
        components[name] * weights[name]
        for name in weights
    )

    return TechnicianRecommendation(
        technician_id=profile.technician_id,
        technician_name=profile.technician_name,
        score=round(score, 6),
        components=components,
    )


def rank_technicians(profiles, priority):

    if priority not in PRIORITY_RANK:
        raise ValueError("Invalid priority")

    profiles = list(profiles)

    identifiers = [
        profile.technician_id
        for profile in profiles
    ]

    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate technician")

    recommendations = [
        score_technician(profile, priority)
        for profile in profiles
    ]

    return sorted(
        recommendations,
        key=lambda item: (
            -item.score,
            -item.components["skill"],
            -item.components["workload"],
            item.technician_id,
        ),
    )


def recommend_technician(profiles, priority):

    profiles = list(profiles)

    ranked = rank_technicians(profiles, priority)

    if priority == "CRITICAL":

        qualified = {
            profile.technician_id
            for profile in profiles
            if profile.skill_level is not None
            and profile.skill_level >= 3
        }

        ranked = [
            item for item in ranked
            if item.technician_id in qualified
        ]

    return ranked[0] if ranked else None
