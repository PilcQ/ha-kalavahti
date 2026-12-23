"""Tests for the bite index model."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.kalavahti.biteindex import (
    SPECIES,
    BiteIndex,
    Conditions,
    best_window,
    compute,
    pressure_score,
    rating,
    water_score,
    wind_score,
)
from custom_components.kalavahti.solunar import Period

NOW = datetime(2026, 12, 16, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("change", "expected"),
    [(-4, 45), (-1, 100), (0, 75), (1, 50), (3, 25), (None, None)],
)
def test_pressure(change, expected) -> None:
    """Slowly falling pressure is best."""
    assert pressure_score(change) == expected


def test_stable_high_pressure_is_a_bit_worse() -> None:
    """A strong high scores lower than normal stable pressure."""
    assert pressure_score(0, 1030) < pressure_score(0, 1010)


def test_wind_and_water() -> None:
    """Light breeze and moderate water temperature are best."""
    assert wind_score(3) == 100
    assert wind_score(15) == 10
    assert water_score(14) == 100
    assert water_score(2) == 45
    assert water_score(None) is None


def test_missing_factors_are_rescaled() -> None:
    """Without pressure, wind and water the index still spans 0–100."""
    result = compute(Conditions(when=NOW))
    assert 0 <= result.value <= 100
    assert set(result.scores) == {"solunar", "light"}


def test_major_period_and_dusk_beat_midday() -> None:
    """Inside a major period at sunset with falling pressure: excellent."""
    good = compute(
        Conditions(
            when=NOW,
            pressure=1005,
            pressure_change_3h=-1.5,
            wind_speed=3,
            water_temp=14,
            sunrise=NOW - timedelta(hours=8),
            sunset=NOW + timedelta(minutes=30),
            periods=[Period("major", "overhead", NOW)],
        )
    )
    bad = compute(
        Conditions(
            when=NOW,
            pressure=1030,
            pressure_change_3h=3,
            wind_speed=14,
            water_temp=26,
            sunrise=NOW - timedelta(hours=10),
            sunset=NOW - timedelta(hours=5),
        )
    )
    assert good.value >= 85 and good.rating == "excellent"
    assert bad.value < 30 and bad.rating == "poor"


def test_rating_bounds() -> None:
    """Rating words cover the whole scale."""
    assert [rating(v) for v in (0, 30, 50, 70, 100)] == [
        "poor",
        "fair",
        "good",
        "excellent",
        "excellent",
    ]


def test_best_window() -> None:
    """Best two consecutive hours are found."""
    series = [
        BiteIndex(NOW + timedelta(hours=h), v, "", {})
        for h, v in enumerate([20, 80, 90, 30])
    ]
    assert best_window(series, 2) == (NOW + timedelta(hours=1), 85)
    assert best_window(series[:1], 2) is None


@pytest.mark.parametrize("species", SPECIES)
def test_species_weights_add_up(species: str) -> None:
    """Weights are per cent and every light and water value is covered."""
    profile = SPECIES[species]
    assert sum(profile.weights.values()) == 100
    assert sum(profile.ice_weights.values()) == 100
    assert (
        profile.light.keys() == profile.ice_light.keys() == {"twilight", "day", "night"}
    )
    assert all(water_score(t, profile.water) is not None for t in range(-1, 35))


def _value(species: str, hour: int, water: float) -> int:
    """Index at a UTC hour when the sun is up 6–18."""
    when = NOW.replace(hour=hour)
    return compute(
        Conditions(
            when=when,
            water_temp=water,
            sunrise=NOW.replace(hour=6),
            sunset=NOW.replace(hour=18),
        ),
        SPECIES[species],
    ).value


def test_species_differ() -> None:
    """Zander likes the night, perch the day, pike cool water."""
    assert _value("kuha", 23, 18) > _value("kuha", 12, 18)
    assert _value("ahven", 12, 18) > _value("ahven", 23, 18)
    assert _value("hauki", 12, 10) > _value("hauki", 12, 23)
