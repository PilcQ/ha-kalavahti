"""Tests for restriction areas."""

from __future__ import annotations

from datetime import date, timedelta
import json
from unittest.mock import AsyncMock

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.kalavahti.api import SuomenkalatError
from custom_components.kalavahti.const import DOMAIN
from custom_components.kalavahti.restrictions import (
    WFS_URL,
    Restriction,
    RestrictionClient,
    bbox,
    contains,
    parse_features,
    parse_rules,
)

from .conftest import RESTRICTION_GEOJSON, SQUARE

TITLE = "Ingarskilajoen vesistön kalastusrajoitus pyydyskalastuskielto"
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


def test_parse_rules_real_texts() -> None:
    """Real KIELLONVOIMASSAOLO texts, with duplicates and odd dates."""
    rules = parse_rules(
        "Ongintakielto (KalL 54 §), voimassa: 1.1-30.4<br>"
        "Pilkintäkielto (KalL 54 §), voimassa: 1.1-30.4<br>"
        "Pilkintäkielto (KalL 54 §), voimassa: 1.1-30.4"
    )
    assert [r.name for r in rules] == [
        "Ongintakielto (KalL 54 §)",
        "Pilkintäkielto (KalL 54 §)",
    ]
    assert rules[0].active(date(2026, 4, 30))
    assert not rules[0].active(date(2026, 5, 1))
    assert rules[0].until(date(2026, 2, 1)) == date(2026, 4, 30)

    odd = parse_rules("Poikkeava rauhoitusaika (KalL 47 §), voimassa: 1.8-31.11")[0]
    assert odd.until(date(2026, 9, 1)) == date(2026, 11, 30)
    assert parse_rules("Kalaväylä (KalL 67 §), voimassa: 1.1-31.12 1.1.-31.12.")[
        0
    ].all_year
    assert parse_rules(None) == ()
    assert parse_rules("tuntematon muoto") == ()


def test_parse_features_merges_polygons() -> None:
    """Polygons of one KIELLONTUNNUS become one restriction."""
    items = parse_features(RESTRICTION_GEOJSON, 61.5, 24.0)
    assert len(items) == 1
    r = items[0]
    assert r.inside and r.id == "3990" and r.title == TITLE
    assert r.valid_from == date(2023, 5, 9)
    assert r.valid_to == date(2030, 12, 31)
    assert r.active(date(2026, 12, 16))
    assert not r.active(date(2026, 7, 1))  # season 1.8–31.12
    assert not r.active(date(2031, 8, 1))  # expired
    d = r.as_dict(date(2026, 12, 16))
    assert d["type"] == "Elinvoimakeskuksen kalastusrajoituspäätös (KalL 53 §)"
    assert d["until"] == "2026-12-31"
    assert d["rules"] == [
        "Elinvoimakeskuksen kalastusrajoituspäätös (KalL 53 §), 1.8.–31.12."
    ]


def test_nearby_distance() -> None:
    """Outside the polygon the distance is estimated."""
    items = parse_features(RESTRICTION_GEOJSON, 61.61, 24.0)
    assert not items[0].inside
    assert 0 < items[0].distance_km < 2


def test_bbox() -> None:
    """Box is about the right size."""
    min_lon, min_lat, max_lon, max_lat = bbox(61.5, 24.0, 2)
    assert min_lon < 24.0 < max_lon and min_lat < 61.5 < max_lat
    assert round(max_lat - min_lat, 3) == round(4 / 110.57, 3)


@pytest.mark.real_clients
async def test_client(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """WFS request uses GeoJSON in lon/lat order over verified HTTPS."""
    aioclient_mock.get(WFS_URL, json=RESTRICTION_GEOJSON)
    items = await RestrictionClient(async_get_clientsession(hass)).async_get(61.5, 24.0)
    assert items[0].inside
    url = aioclient_mock.mock_calls[0][1]
    assert url.scheme == "https"
    query = url.query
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
    await hass.async_block_till_done(wait_background_tasks=True)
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
    assert state.attributes["restrictions"][0]["title"] == TITLE
    assert state.attributes["nearby_count"] == 0


@pytest.mark.freeze_time("2026-07-01 10:00:00+00:00")
async def test_binary_sensor_off_season(hass: HomeAssistant) -> None:
    """Outside the ban's season the sensor is off."""
    entry = await _setup(hass)
    state = _state(hass, entry)
    assert state.state == STATE_OFF
    assert state.attributes["restrictions"] == []


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_binary_sensor_outside(hass: HomeAssistant) -> None:
    """Just outside the area the sensor is off and the area is nearby."""
    entry = await _setup(hass, lat=61.61)
    state = _state(hass, entry)
    assert state.state == STATE_OFF
    assert state.attributes["nearby"][0]["title"] == TITLE


async def test_binary_sensor_unavailable(
    hass: HomeAssistant, mock_restrictions_api: AsyncMock
) -> None:
    """WFS outage makes only this sensor unavailable."""
    mock_restrictions_api.side_effect = SuomenkalatError("down")
    entry = await _setup(hass)
    assert _state(hass, entry).state == STATE_UNAVAILABLE


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_diagnostics(hass: HomeAssistant) -> None:
    """Diagnostics redact coordinates and list ban names."""
    from custom_components.kalavahti.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    entry = await _setup(hass)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"]["latitude"] == "**REDACTED**"
    assert diag["restrictions"]["rules"] == [
        "Elinvoimakeskuksen kalastusrajoituspäätös (KalL 53 §)"
    ]


def test_storage_round_trip() -> None:
    """A restriction survives .storage unchanged."""
    items = parse_features(RESTRICTION_GEOJSON, 61.5, 24.0)
    rows = json.loads(json.dumps([r.to_storage() for r in items]))
    assert [Restriction.from_storage(row) for row in rows] == items


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_outage_keeps_known_restriction(
    hass: HomeAssistant, mock_restrictions_api: AsyncMock, freezer
) -> None:
    """An outage, even over a restart, shows the last answer as unchecked."""
    entry = await _setup(hass)
    assert _state(hass, entry).attributes["check_failed"] is False

    mock_restrictions_api.side_effect = SuomenkalatError("down")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    state = _state(hass, entry)
    assert state.state == STATE_ON
    assert state.attributes["check_failed"] is True
    assert state.attributes["last_checked"].startswith("2026-12-16T10:00")
    coordinator = entry.runtime_data.restrictions
    assert coordinator.update_interval == timedelta(minutes=30)

    # Two weeks without an answer: no longer trusted.
    freezer.tick(timedelta(days=14, hours=13))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    coordinator.async_update_listeners()
    assert _state(hass, entry).state == STATE_UNAVAILABLE


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_saved_answer_only_for_same_place(
    hass: HomeAssistant, mock_restrictions_api: AsyncMock
) -> None:
    """After moving the location, the old place's areas are not shown."""
    entry = await _setup(hass)
    mock_restrictions_api.side_effect = SuomenkalatError("down")
    hass.config_entries.async_update_entry(entry, data={**entry.data, "latitude": 62.5})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _state(hass, entry).state == STATE_UNAVAILABLE


@pytest.mark.freeze_time("2026-12-31 21:00:00+00:00")
async def test_season_ends_at_midnight(
    hass: HomeAssistant, mock_restrictions_api: AsyncMock, freezer
) -> None:
    """The season 1.8.–31.12. ends at local midnight without a new fetch."""
    await hass.config.async_set_time_zone("Europe/Helsinki")
    entry = await _setup(hass)
    assert _state(hass, entry).state == STATE_ON
    calls = mock_restrictions_api.await_count
    freezer.move_to("2026-12-31 22:00:06+00:00")
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_restrictions_api.await_count == calls
    assert _state(hass, entry).state == STATE_OFF


async def test_remove_deletes_saved_answer(hass: HomeAssistant, hass_storage) -> None:
    """Removing the location removes its file."""
    entry = await _setup(hass)
    key = f"{DOMAIN}.restrictions.{entry.entry_id}"
    assert key in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    assert key not in hass_storage
