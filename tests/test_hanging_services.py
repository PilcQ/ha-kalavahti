"""Services that do not answer must not hold up Home Assistant or each other."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.kalavahti.api import (
    SYKE_MAX_PAGES,
    SYKE_URL,
    SuomenkalatError,
    SykeClient,
)
from custom_components.kalavahti.const import DOMAIN, LAKES_REFRESH
from custom_components.kalavahti.data import (
    LAKES_RETRY,
    STORAGE_KEY,
    SYKE_RETRY,
    KalavahtiData,
    lakes_to_storage,
)
from custom_components.kalavahti.restrictions import (
    WFS_URL,
    RestrictionClient,
    parse_rules,
)

from .conftest import LAKES

LAKES_CLIENT = "custom_components.kalavahti.api.SuomenkalatClient.async_get_lakes"


async def _hang(*_args, **_kwargs):
    await asyncio.Event().wait()


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Mökki",
        unique_id="61.5000,24.0000",
        data={"name": "Mökki", "latitude": 61.5, "longitude": 24.0},
        options={"water_type": "lake", "vuoksi_watershed": False},
    )
    entry.add_to_hass(hass)
    return entry


def _state(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    registry = er.async_get(hass)
    for platform in ("sensor", "binary_sensor"):
        if entity_id := registry.async_get_entity_id(
            platform, DOMAIN, f"{entry.entry_id}_{key}"
        ):
            return hass.states.get(entity_id).state
    raise AssertionError(key)


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_setup_does_not_wait_for_any_service(
    hass: HomeAssistant,
    mock_rules_api: AsyncMock,
    mock_weather_apis: dict[str, AsyncMock],
    mock_restrictions_api: AsyncMock,
    mock_vesla: AsyncMock,
) -> None:
    """Every service hangs: rules and saved restrictions still show at once."""
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _state(hass, entry, "restriction_area") == STATE_ON

    for mock in (
        mock_rules_api,
        *mock_weather_apis.values(),
        mock_restrictions_api,
        mock_vesla,
    ):
        mock.side_effect = _hang
    async with asyncio.timeout(3):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert _state(hass, entry, "protected_species") != STATE_UNAVAILABLE
    assert _state(hass, entry, "restriction_area") == STATE_ON
    assert _state(hass, entry, "bite_index") == STATE_UNAVAILABLE

    # Requests still running do not hold up the unload either.
    async with asyncio.timeout(3):
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_failed_syke_is_asked_once_for_all_locations(
    hass: HomeAssistant, mock_weather_apis: dict[str, AsyncMock], freezer
) -> None:
    """Locations share a failure for a while instead of queueing for their own."""
    data = KalavahtiData(hass)
    for key, get in (
        ("ice", data.async_get_ice),
        ("stations", data.async_get_stations),
    ):
        mock = mock_weather_apis[key]
        good = mock.return_value
        mock.side_effect = SuomenkalatError("down")
        assert await asyncio.gather(get(), get(), get()) == [[], [], []]
        assert mock.await_count == 1
        freezer.tick(SYKE_RETRY)
        mock.side_effect = None
        assert await get() == good
        assert mock.await_count == 2


@pytest.mark.freeze_time("2026-12-16 10:00:00+00:00")
async def test_water_reading_survives_a_failed_request(
    hass: HomeAssistant, mock_weather_apis: dict[str, AsyncMock], freezer
) -> None:
    """One failed request does not change the index; an old reading is dropped."""
    entry = _entry(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    bite = entry.runtime_data.bite
    assert bite.data.water_temp == 1.5
    mock_weather_apis["latest"].side_effect = SuomenkalatError("down")
    await bite.async_refresh()
    assert bite.data.water_temp == 1.5
    freezer.tick(timedelta(days=3))
    await bite.async_refresh()
    assert bite.data.water_temp is None


async def _save(hass: HomeAssistant, hass_storage, lakes: list) -> None:
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "key": STORAGE_KEY,
        "data": {
            "fetched_at": (
                dt_util.utcnow() - LAKES_REFRESH - timedelta(days=1)
            ).isoformat(),
            "lakes": lakes,
        },
    }


async def test_old_lake_list_is_renewed_in_the_background(
    hass: HomeAssistant, hass_storage, freezer
) -> None:
    """The user does not wait for the weekly download, nor for its failures."""
    old = LAKES[:2]
    await _save(
        hass, hass_storage, await hass.async_add_executor_job(lakes_to_storage, old)
    )
    data = KalavahtiData(hass)
    with patch(LAKES_CLIENT, new=AsyncMock(side_effect=_hang)) as download:
        async with asyncio.timeout(3):
            assert await data.async_get_lakes() == old
            assert await data.async_get_lakes() == old
        assert download.call_count == 1
        data.async_shutdown()
        await hass.async_block_till_done(wait_background_tasks=True)
        assert await data.async_get_lakes() == old
        assert download.call_count == 1  # not again right after a failure
    freezer.tick(LAKES_RETRY + timedelta(seconds=1))
    with patch(LAKES_CLIENT, new=AsyncMock(return_value=LAKES)):
        await data.async_get_lakes()
        await hass.async_block_till_done(wait_background_tasks=True)
        assert await data.async_get_lakes() == LAKES
    assert len(hass_storage[STORAGE_KEY]["data"]["lakes"]) == len(LAKES)


async def test_first_download_is_shared(hass: HomeAssistant, hass_storage) -> None:
    """Everyone who waits for the first list gets the same answer or failure."""
    data = KalavahtiData(hass)

    async def fail_slowly():
        await asyncio.sleep(0.05)
        raise SuomenkalatError

    with patch(LAKES_CLIENT, new=AsyncMock(side_effect=fail_slowly)) as download:
        results = await asyncio.gather(
            data.async_get_lakes(), data.async_get_lakes(), return_exceptions=True
        )
        assert [type(r) for r in results] == [SuomenkalatError] * 2
        assert download.await_count == 1
        # The user can try again at once.
        with pytest.raises(SuomenkalatError):
            await data.async_get_lakes()
        assert download.await_count == 2


async def test_broken_saved_lakes_are_downloaded_again(
    hass: HomeAssistant, hass_storage
) -> None:
    """A broken file does not block adding locations for good."""
    await _save(hass, hass_storage, [{"wrong": 1}])
    with patch(LAKES_CLIENT, new=AsyncMock(return_value=LAKES)):
        assert await KalavahtiData(hass).async_get_lakes() == LAKES


@pytest.mark.real_clients
async def test_endless_paging_ends(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A next link that leads back to the same page does not loop for ever."""
    url = f"{SYKE_URL}/Paikka"
    aioclient_mock.get(url, json={"value": [{}], "odata.nextLink": url})
    with pytest.raises(SuomenkalatError):
        await SykeClient(async_get_clientsession(hass)).async_get_stations()
    assert aioclient_mock.call_count == SYKE_MAX_PAGES


@pytest.mark.real_clients
@pytest.mark.parametrize("answer", [[], {"value": None}, {"error": "x"}])
async def test_unexpected_syke_answer(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, answer
) -> None:
    """An answer of the wrong shape is an ordinary failure."""
    aioclient_mock.get(f"{SYKE_URL}/Jaanpaksuus", json=answer)
    with pytest.raises(SuomenkalatError):
        await SykeClient(async_get_clientsession(hass)).async_get_ice("2026-12-09")


@pytest.mark.real_clients
async def test_unexpected_restriction_answer(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Bad features are an ordinary failure, so the check is retried soon."""
    aioclient_mock.get(WFS_URL, json={"features": ["x"]})
    with pytest.raises(SuomenkalatError):
        await RestrictionClient(async_get_clientsession(hass)).async_get(61.5, 24.0)


def test_impossible_month_is_ignored() -> None:
    """A typo in the source cannot break the sensor."""
    assert parse_rules("Ongintakielto, voimassa: 1.1-30.13") == ()
