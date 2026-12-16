"""Tests for the local solunar calculation."""

from datetime import UTC, datetime, timedelta

from custom_components.kalavahti.solunar import (
    moon_phase,
    phase_name,
    solunar_periods,
)


def test_known_full_and_new_moon() -> None:
    """Phase is near 0.5 at a known full moon and near 0 at a new moon."""
    # Full moon 2024-01-25 17:54 UTC, new moon 2024-01-11 11:57 UTC.
    assert abs(moon_phase(datetime(2024, 1, 25, 17, 54, tzinfo=UTC)) - 0.5) < 0.02
    new = moon_phase(datetime(2024, 1, 11, 11, 57, tzinfo=UTC))
    assert min(new, 1 - new) < 0.02
    assert phase_name(0.5) == "full_moon"
    assert phase_name(0.99) == "new_moon"


def test_periods_in_a_day() -> None:
    """A normal day in Helsinki has two transits and usually a rise and set."""
    periods = solunar_periods(datetime(2026, 12, 16, tzinfo=UTC), 24, 60.17, 24.94)
    events = [p.event for p in periods]
    assert events.count("overhead") == 1
    assert events.count("underfoot") == 1
    assert "moonrise" in events and "moonset" in events
    major = next(p for p in periods if p.kind == "major")
    assert major.end - major.start == timedelta(hours=2)


def test_transits_move_about_50_minutes_a_day() -> None:
    """The moon transits roughly 50 minutes later each day."""

    def overhead(day: int) -> datetime:
        ps = solunar_periods(datetime(2026, 12, day, tzinfo=UTC), 24, 60.17, 24.94)
        return next(p.peak for p in ps if p.event == "overhead")

    delta = overhead(17) - overhead(16)
    assert timedelta(hours=24, minutes=30) < delta < timedelta(hours=25, minutes=10)


def test_polar_night_still_has_transits() -> None:
    """Above the Arctic Circle transits exist even if the moon never rises."""
    periods = solunar_periods(datetime(2026, 12, 16, tzinfo=UTC), 24, 69.9, 27.0)
    assert any(p.kind == "major" for p in periods)
