
"""Tests for technician recommendation."""

from dataclasses import replace

import pytest

from app.ml.technician_recommender import (
    TechnicianProfile,
    score_technician,
    rank_technicians,
    recommend_technician,
)


@pytest.fixture
def technician():
    return TechnicianProfile(
        technician_id=1,
        technician_name="Technician A",
        skill_level=4,
        total_tickets=20,
        resolved_tickets=18,
        active_tickets=2,
        critical_active_tickets=0,
        service_resolved_tickets=12,
        avg_resolution_hours=4.0,
    )


@pytest.mark.parametrize(
    "priority",
    ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
)
def test_score_range(technician, priority):
    result = score_technician(technician, priority)
    assert 0 <= result.score <= 1
    assert len(result.components) == 5


@pytest.mark.parametrize(
    "changes",
    [
        {"skill_level": 1},
        {"total_tickets": 30, "active_tickets": 12},
        {"critical_active_tickets": 2},
        {"service_resolved_tickets": 0},
        {"avg_resolution_hours": 72},
        {"resolved_tickets": 12},
    ],
)
def test_prefer_better_profile(technician, changes):
    alternative = replace(
        technician,
        technician_id=2,
        **changes,
    )

    result = recommend_technician(
        [alternative, technician],
        "HIGH",
    )

    assert result.technician_id == 1


def test_new_technician():
    profile = TechnicianProfile(
        technician_id=1,
        technician_name="New technician",
        skill_level=3,
    )

    assert 0 <= score_technician(
        profile, "HIGH"
    ).score <= 1


def test_unknown_skill(technician):
    profile = replace(
        technician, skill_level=None
    )

    result = score_technician(profile, "HIGH")

    assert result.components["skill"] == 0


def test_no_technicians():
    assert recommend_technician([], "HIGH") is None


@pytest.mark.parametrize("skill", [None, 1, 2])
def test_critical_requires_skill(technician, skill):
    profile = replace(
        technician, skill_level=skill
    )

    assert recommend_technician(
        [profile], "CRITICAL"
    ) is None


def test_critical_qualified_technician(technician):
    junior = replace(
        technician,
        technician_id=2,
        skill_level=2,
    )

    result = recommend_technician(
        [junior, technician], "CRITICAL"
    )

    assert result.technician_id == 1


def test_deterministic_ranking(technician):
    second = replace(
        technician, technician_id=2
    )

    result = rank_technicians(
        [second, technician], "HIGH"
    )

    assert [
        item.technician_id for item in result
    ] == [1, 2]


def test_duplicate_technician(technician):
    with pytest.raises(ValueError):
        rank_technicians(
            [technician, technician], "HIGH"
        )


@pytest.mark.parametrize(
    "changes",
    [
        {"skill_level": 0},
        {"skill_level": 6},
        {"skill_level": -1},
        {"avg_resolution_hours": -1},
        {"avg_resolution_hours": float("nan")},
        {"avg_resolution_hours": float("inf")},
        {"active_tickets": -1},
        {"resolved_tickets": 30},
        {"critical_active_tickets": 3},
        {"service_resolved_tickets": 30},
        {"technician_id": 0},
    ],
)
def test_invalid_profile(technician, changes):
    with pytest.raises(ValueError):
        score_technician(
            replace(technician, **changes),
            "HIGH",
        )


def test_invalid_priority(technician):
    with pytest.raises(ValueError):
        score_technician(
            technician, "UNKNOWN"
        )
