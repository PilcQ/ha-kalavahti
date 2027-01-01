"""Tests for the bite coordinator and sensors."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kalavahti.api import IceReading, Station, SuomenkalatError
from custom_components.kalavahti.const import DOMAIN
from custom_components.kalavahti.coordinator import build_bite_data

from .conftest import make_weather


async def _setup(hass: HomeAssistant, water_type: str = "lake") -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Koti",
        data={"name": "Koti", "latitude": 61.5, "longitude": 24.0, "lake_name": None},
        options={"water_type": water_type, "vuoksi_watershed": False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def _state(hass: HomeAssistant, entry: MockConfigEntry, key: str):
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{key}"
    )
    return hass.states.get(entity_id)


def test_build_bite_data() -> None:
    """Index, 48 h forecast, pressure trend and best window are computed."""
    now = datetime(2026, 12, 16, 10, 20, tzinfo=UTC)
    start = int(datetime(2026, 12, 15, tzinfo=UTC).timestamp())
    data = build_bite_data(make_weather(start), now, 61.5, 24.0, None)
    assert 0 <= data.now.value <= 100
    assert len(data.hourly) == 48
    assert data.pressure_change_3h == -1.5
    assert data.now.scores["pressure"] == 100
    assert "water" not in data.now.scores
    assert data.best_today is not None
    assert all(p.end >= now for p in data.periods)


@pytest.mark.freeze_time("2026-12-16 10:20:00+00:00")
async def test_bite_sensors(hass: HomeAssistant) -> None:
    """Bite sensors appear with forecast, rating and water temperature."""
    entry = await _setup(hass)

    index = _state(hass, entry, "bite_index")
    assert 0 <= int(index.state) <= 100
    assert len(index.attributes["forecast"]) == 48
    assert index.attributes["moon_phase"]
    assert index.attributes["solunar"]
    assert index.attributes["weights"].keys() == index.attributes["scores"].keys()
    assert index.attributes["weights"]["pressure"] == 35

    for species in ("kuha", "hauki", "ahven"):
        fish = _state(hass, entry, f"bite_index_{species}")
        assert 0 <= int(fish.state) <= 100
        assert fish.attributes["best_today_start"].startswith("2026-12-16")

    assert _state(hass, entry, "bite_rating").state in {
        "poor",
        "fair",
        "good",
        "excellent",
    }
    assert _state(hass, entry, "best_time_today").state.startswith("2026-12-16")
    assert float(_state(hass, entry, "pressure_change_3h").state) == -1.5

    water = _state(hass, entry, "water_temperature")
    assert float(water.state) == 1.5
    assert water.attributes["station"] == "Pielinen, Nurmes"


@pytest.mark.freeze_time("2026-12-16 10:20:00+00:00")
async def test_old_water_reading_is_ignored(
    hass: HomeAssistant, mock_weather_apis: dict[str, AsyncMock]
) -> None:
    """Readings older than three days (e.g. ice cover) are not used."""
    mock_weather_apis["latest"].return_value = ("2026-10-21T00:00:00", 6.8)
    entry = await _setup(hass)
    assert _state(hass, entry, "water_temperature").state == STATE_UNAVAILABLE
    assert "water" not in _state(hass, entry, "bite_index").attributes["scores"]


async def test_weather_outage_keeps_rules(
    hass: HomeAssistant, mock_weather_apis: dict[str, AsyncMock]
) -> None:
    """Without weather the bite sensors are unavailable but rules still work."""
    mock_weather_apis["weather"].side_effect = SuomenkalatError("down")
    entry = await _setup(hass)
    assert _state(hass, entry, "bite_index").state == STATE_UNAVAILABLE
    assert _state(hass, entry, "protected_species").state != STATE_UNAVAILABLE


def _ice(
    thickness: int | None, day: str = "2026-12-10", lat: float = 61.6
) -> IceReading:
    return IceReading(
        Station(1, "Näsijärvi", lat, 24.0), day, thickness, None, thickness is None
    )


@pytest.mark.freeze_time("2026-12-16 10:20:00+00:00")
async def test_ice_fishing_mode(
    hass: HomeAssistant, mock_weather_apis: dict[str, AsyncMock]
) -> None:
    """A measured ice cover nearby switches the index to ice fishing."""
    mock_weather_apis["ice"].return_value = [_ice(40, lat=61.9), _ice(22)]
    entry = await _setup(hass)
    ice = _state(hass, entry, "ice_thickness")
    assert float(ice.state) == 22
    assert ice.attributes["distance_km"] == 11.1
    index = _state(hass, entry, "bite_index")
    assert index.attributes["mode"] == "ice"
    assert index.attributes["weights"] == {
        "pressure": 40,
        "solunar": 20,
        "light": 20,
        "air": 10,
        "wind": 10,
    }


@pytest.mark.freeze_time("2026-12-16 10:20:00+00:00")
async def test_weak_ice_is_not_ice_fishing(
    hass: HomeAssistant, mock_weather_apis: dict[str, AsyncMock]
) -> None:
    """Too weak ice: warned about, no invented number, no ice fishing index."""
    mock_weather_apis["ice"].return_value = [_ice(None)]
    entry = await _setup(hass)
    ice = _state(hass, entry, "ice_thickness")
    assert ice.state == STATE_UNKNOWN
    assert ice.attributes["weak_ice"] is True
    assert _state(hass, entry, "bite_index").attributes["mode"] == "open_water"


@pytest.mark.freeze_time("2026-12-16 10:20:00+00:00")
@pytest.mark.parametrize(
    ("reading", "water_type"),
    [
        (_ice(30, day="2026-12-01"), "lake"),  # too old
        (_ice(30, lat=62.5), "lake"),  # too far
        (_ice(30), "sea"),  # lake stations say nothing about the sea
        (_ice(30), "river"),
    ],
)
async def test_ice_not_applicable(
    hass: HomeAssistant,
    mock_weather_apis: dict[str, AsyncMock],
    reading: IceReading,
    water_type: str,
) -> None:
    """Old, distant and lake readings for other waters are not used."""
    mock_weather_apis["ice"].return_value = [reading]
    entry = await _setup(hass, water_type)
    assert _state(hass, entry, "ice_thickness").state == STATE_UNAVAILABLE
    assert _state(hass, entry, "bite_index").attributes["mode"] == "open_water"


async def test_ice_outage(
    hass: HomeAssistant, mock_weather_apis: dict[str, AsyncMock]
) -> None:
    """Without the ice service everything else works."""
    mock_weather_apis["ice"].side_effect = SuomenkalatError("down")
    entry = await _setup(hass)
    assert _state(hass, entry, "ice_thickness").state == STATE_UNAVAILABLE
    assert _state(hass, entry, "bite_index").state != STATE_UNAVAILABLE
