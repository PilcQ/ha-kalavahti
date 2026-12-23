"""Tests for the bite coordinator and sensors."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kalavahti.api import SuomenkalatError
from custom_components.kalavahti.const import DOMAIN
from custom_components.kalavahti.coordinator import build_bite_data

from .conftest import make_weather


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Koti",
        data={"name": "Koti", "latitude": 61.5, "longitude": 24.0, "lake_name": None},
        options={"water_type": "lake", "vuoksi_watershed": False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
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
