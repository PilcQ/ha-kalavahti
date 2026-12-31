"""Tests for the sunrise and sunset at the fishing place."""

from __future__ import annotations

from datetime import date
from zoneinfo import ZoneInfo

import pytest

from custom_components.kalavahti.coordinator import sun_times, sun_up_at_noon

HELSINKI = ZoneInfo("Europe/Helsinki")


@pytest.mark.parametrize("lat", [60.2, 61.7, 65.0])
def test_sun_rises_and_sets_at_midsummer(lat: float) -> None:
    """The twilight lasts all night, but the sun still sets."""
    rise, down = sun_times(lat, 25, date(2027, 6, 21))
    assert rise and down
    assert rise < down


def test_known_times_in_local_time() -> None:
    """Helsinki on New Year's Day: about 9.24 and 15.24."""
    rise, down = sun_times(60.17, 24.94, date(2027, 1, 1), HELSINKI)
    assert (rise.hour, down.hour) == (9, 15)
    assert abs(rise.minute - 24) <= 3
    assert abs(down.minute - 24) <= 3


def test_midnight_sun_and_polar_night() -> None:
    """No times in Utsjoki, but the two cases are told apart."""
    for day, up in ((date(2027, 6, 21), True), (date(2027, 12, 21), False)):
        assert sun_times(69.9, 27, day) == (None, None)
        assert sun_up_at_noon(69.9, 27, day) is up
