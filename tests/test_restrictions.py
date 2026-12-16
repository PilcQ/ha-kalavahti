"""Tests for restriction areas."""

from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.kalavahti.api import SuomenkalatError
from custom_components.kalavahti.const import DOMAIN
from custom_components.kalavahti.restrictions import (
    WFS_URL,
    RestrictionClient,
    bbox,
    contains,
    parse_features,
)

from .conftest import RESTRICTION_GEOJSON, SQUARE

DONUT = {
    "type": "MultiPolygon",
    "coordinates": [
        [
            [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
            [[4, 4], [6, 4], [6, 6], [4, 6], [4, 4]],
        ],
        [[[20, 20], [21, 20], [21, 21], [20, 21], [20, 20]]],
    ],
}


def test_contains() -> None:
    """Polygons, holes and multipolygons."""
    assert contains(SQUARE, 24.0, 61.5)
    assert not contains(SQUARE, 24.2, 61.5)
    assert contains(DONUT, 2, 2)
    assert not contains(DONUT, 5, 5)  # in the hole
    assert contains(DONUT, 20.5, 20.5)
    assert not contains(None, 0, 0)
    assert not contains({"type": "Point", "coordinates": [0, 0]}, 0, 0)


def test_parse_features_fields_and_order() -> None:
    """Display fields are picked by name, inside areas come first."""
    near = {
        "id": "x",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [[24.03, 61.5], [24.04, 61.5], [24.04, 61.51], [24.03, 61.5]]
            ],
        },
        "properties": {
            "KOHDE_NIMI": "Lahti",
            "alkupvm": "1.5.2026",
            "loppupvm": "31.5.2026",
        },
    }
    payload = {"features": [near, *RESTRICTION_GEOJSON["features"]]}
    items = parse_features(payload, 61.5, 24.0)
    assert [r.title for r in items] == ["Koskialue", "Lahti"]
    first, second = items
    assert first.inside and first.kind == "Kalastuskielto"
    assert first.url == "https://kalastusrajoitus.fi/1"
    assert not second.inside and 0 < second.distance_km < 2
    assert second.valid_from == date(2026, 5, 1)
    assert second.active(date(2026, 5, 15))
    assert not second.active(date(2026, 6, 1))
    assert first.as_dict()["valid_to"] == "2030-12-31"


def test_bbox() -> None:
    """Box is about the right size."""
    min_lon, min_lat, max_lon, max_lat = bbox(61.5, 24.0, 2)
    assert min_lon < 24.0 < max_lon and min_lat < 61.5 < max_lat
    assert round(max_lat - min_lat, 3) == round(4 / 110.57, 3)


@pytest.mark.real_clients
async def test_client(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """WFS request uses GeoJSON in lon/lat order."""
    aioclient_mock.get(WFS_URL, json=RESTRICTION_GEOJSON)
    items = await RestrictionClient(async_get_clientsession(hass)).async_get(61.5, 24.0)
    assert items[0].inside
    query = aioclient_mock.mock_calls[0][1].query
    assert query["outputFormat"] == "application/json"
    assert query["bbox"].endswith(",EPSG:4326")
    assert query["typeNames"] == "avoin:kalastusrajoitus"


@pytest.mark.real_clients
async def test_client_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Server errors become SuomenkalatError."""
    aioclient_mock.get(WFS_URL, status=503)
    with pytest.raises(SuomenkalatError):
        await RestrictionClient(async_get_clientsession(hass)).async_get(61.5, 24.0)


async def _setup(hass: HomeAssistant, lat: float = 61.5) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Koti",
        data={"name": "Koti", "latitude": lat, "longitude": 24.0, "lake_name": None},
        options={"water_type": "lake", "vuoksi_watershed": False},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _state(hass: HomeAssistant, entry: MockConfigEntry):
    entity_id = er.async_get(hass).async_get_entity_id(
        "binary_sensor", DOMAIN, f"{entry.entry_id}_restriction_area"
    )
    return hass.states.get(entity_id)


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_binary_sensor_inside(hass: HomeAssistant) -> None:
    """Inside an active area the sensor is on and lists it."""
    entry = await _setup(hass)
    state = _state(hass, entry)
    assert state.state == STATE_ON
    assert state.attributes["restrictions"][0]["title"] == "Koskialue"
    assert state.attributes["nearby_count"] == 0


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_binary_sensor_outside(hass: HomeAssistant) -> None:
    """Just outside the area the sensor is off and the area is nearby."""
    entry = await _setup(hass, lat=61.61)
    state = _state(hass, entry)
    assert state.state == STATE_OFF
    assert state.attributes["nearby"][0]["title"] == "Koskialue"


async def test_binary_sensor_unavailable(
    hass: HomeAssistant, mock_restrictions_api: AsyncMock
) -> None:
    """WFS outage makes only this sensor unavailable."""
    mock_restrictions_api.side_effect = SuomenkalatError("down")
    entry = await _setup(hass)
    assert _state(hass, entry).state == STATE_UNAVAILABLE


async def test_diagnostics(hass: HomeAssistant) -> None:
    """Diagnostics redact coordinates and list WFS property names."""
    from custom_components.kalavahti.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = await _setup(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"]["latitude"] == "**REDACTED**"
    assert "nimi" in diag["restrictions"]["property_names"]
