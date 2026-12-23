"""Tests for the HTTP clients against mocked responses."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.kalavahti.api import (
    API_BASE,
    OPEN_METEO_URL,
    SYKE_URL,
    OpenMeteoClient,
    SuomenkalatClient,
    SuomenkalatError,
    SykeClient,
    ddmmss_to_degrees,
)

pytestmark = pytest.mark.real_clients


async def test_lakes(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Lake rows are parsed and broken rows skipped."""
    aioclient_mock.get(
        f"{API_BASE}/jarvet.json",
        json={
            "data": [
                {
                    "nimi": "Saimaa",
                    "kunta": "Taipalsaari",
                    "leveysaste": 61.3,
                    "pituusaste": 28.1,
                    "ha": 137703,
                },
                {"nimi": "Rikki"},
            ]
        },
    )
    lakes = await SuomenkalatClient(async_get_clientsession(hass)).async_get_lakes()
    assert [lake.name for lake in lakes] == ["Saimaa"]
    assert lakes[0].label == "Saimaa (Taipalsaari, 137703 ha)"


async def test_rules_bad_payload(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A payload without a data list is an error."""
    aioclient_mock.get(f"{API_BASE}/saannot.json", json={"oops": True})
    with pytest.raises(SuomenkalatError):
        await SuomenkalatClient(async_get_clientsession(hass)).async_get_rules()


async def test_http_error(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """HTTP errors become SuomenkalatError."""
    aioclient_mock.get(f"{API_BASE}/jarvet.json", status=500)
    with pytest.raises(SuomenkalatError):
        await SuomenkalatClient(async_get_clientsession(hass)).async_get_lakes()


async def test_open_meteo(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Hourly arrays are read."""
    aioclient_mock.get(
        OPEN_METEO_URL,
        json={
            "hourly": {
                "time": [1765843200, 1765846800],
                "surface_pressure": [1001.2, 1000.4],
                "wind_speed_10m": [3.1, None],
                "wind_direction_10m": [200, 210],
                "temperature_2m": [-1.0, -1.5],
            }
        },
    )
    w = await OpenMeteoClient(async_get_clientsession(hass)).async_get_hourly(
        61.5, 24.0
    )
    assert w.times == [1765843200, 1765846800]
    assert w.wind_speed == [3.1, None]
    assert aioclient_mock.mock_calls[0][1].query["wind_speed_unit"] == "ms"


async def test_open_meteo_bad(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Missing keys are an error."""
    aioclient_mock.get(OPEN_METEO_URL, json={"error": True})
    with pytest.raises(SuomenkalatError):
        await OpenMeteoClient(async_get_clientsession(hass)).async_get_hourly(
            61.5, 24.0
        )


def test_ddmmss() -> None:
    """SYKE DDMMSS coordinates convert to degrees."""
    assert ddmmss_to_degrees(633838) == pytest.approx(63.6439, abs=1e-4)


async def test_syke(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Stations follow paging, latest reading is parsed."""
    aioclient_mock.get(
        f"{SYKE_URL}/Paikka",
        json={
            "value": [
                {
                    "Paikka_Id": 1658,
                    "Nimi": "Pielinen, Nurmes",
                    "KoordLat": 633229,
                    "KoordLong": 290805,
                }
            ],
        },
    )
    aioclient_mock.get(
        f"{SYKE_URL}/LampoPintavesi",
        json={
            "value": [{"Paikka_Id": 1658, "Aika": "2026-10-21T00:00:00", "Arvo": "6.8"}]
        },
    )
    client = SykeClient(async_get_clientsession(hass))
    stations = await client.async_get_stations()
    assert stations[0].id == 1658
    assert stations[0].latitude == pytest.approx(63.5414, abs=1e-3)
    assert await client.async_get_latest(1658) == ("2026-10-21T00:00:00", 6.8)


def _ice_row(station: int, day: str, kind: int, value: int) -> dict:
    """Row layout of Jaanpaksuus with $expand=Paikka (23.12.2026)."""
    return {
        "Paikka": {
            "Paikka_Id": station,
            "Nimi": "Unari, Sodankylä",
            "KoordLat": "670813",
            "KoordLong": "254450",
        },
        "Paikka_Id": station,
        "Aika": f"{day}T00:00:00",
        "Arvo": value,
        "Lippu_Id": kind,
    }


async def test_syke_ice(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """The newest day of each station counts; too weak ice has no thickness."""
    aioclient_mock.get(
        f"{SYKE_URL}/Jaanpaksuus",
        json={
            "value": [
                _ice_row(514, "2026-12-08", 43, 0),
                _ice_row(514, "2026-12-19", 41, 30),
                _ice_row(514, "2026-12-19", 113, 21),
                _ice_row(401, "2026-12-10", 41, 5),
                _ice_row(401, "2026-12-20", 43, 0),
                _ice_row(500, "2026-12-20", 113, 7),  # no total: ignored
                {"Paikka_Id": 1},
            ]
        },
    )
    client = SykeClient(async_get_clientsession(hass))
    readings = {r.station.id: r for r in await client.async_get_ice("2026-12-09")}
    assert readings.keys() == {514, 401}
    good, weak = readings[514], readings[401]
    assert (good.measured, good.thickness, good.clear_ice, good.weak) == (
        "2026-12-19",
        30,
        21,
        False,
    )
    assert good.station.latitude == pytest.approx(67.137, abs=1e-3)
    assert (weak.thickness, weak.weak) == (None, True)
    query = aioclient_mock.mock_calls[0][1].query
    assert query["$filter"].startswith("Aika ge datetime'2026-12-09T00:00:00'")
    assert query["$expand"] == "Paikka"
