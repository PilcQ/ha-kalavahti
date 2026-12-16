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
