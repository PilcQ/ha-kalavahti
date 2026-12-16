"""Tests for the bite index model."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.kalavahti.biteindex import (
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
