"""Tests for SYKE's water quality client."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.kalavahti.api import SuomenkalatError
from custom_components.kalavahti.water import (
    VESLA_URL,
    VeslaClient,
    WaterQuality,
    colour_of,
    pick_lake,
    secchi_of,
)


def _site(site: int, lat: str, code: str, kind: str | None, lake: str) -> dict:
    """Row layout of Site_Wide (31.12.2026)."""
    return {
        "Site_Id": site,
        "Lake": lake,
        "LakeCode": code,
        "WaterbodyType": kind,
        "CoordEUREFFIN_WGS84_Lat": lat,
        "CoordEUREFFIN_WGS84_Long": "23.77030",
    }


SITES = [
    _site(1, "61.60000", "35.311.1.001", "Pienet kangasmaiden joet", "Näsijärvi (N60 95.40)x1"),
    _site(2, "61.50845", "35.311.1.001", "Suuret humusjärvet (Sh)", "Näsijärvi (N60 95.40)x1"),
    _site(3, "61.60010", "35.311.1.009", None, "Näsijärven lampi"),
    {"Site_Id": 4, "Lake": None, "LakeCode": None},
]  # fmt: skip


def test_pick_lake() -> None:
    """Exact name, nearest site, and the type of a lake instead of a river."""
    assert pick_lake(SITES, "Näsijärvi", 61.6, 23.77, 30) == (
        1,
        "35.311.1.001",
        "Näsijärvi",
        "Suuret humusjärvet (Sh)",
    )
    # Without a name the nearest lake counts, but only close by.
    assert pick_lake(SITES, None, 61.6001, 23.7703, 3)[2] == "Näsijärven lampi"
    assert pick_lake(SITES, None, 62.5, 23.77, 3) is None
    assert pick_lake(SITES, "Pyhäjärvi", 61.6, 23.77, 30) is None


def test_medians() -> None:
    """Surface samples only; ranges, text numbers and gaps are handled."""
    rows = [
        {"Value": 40.0, "SampleDepth_m": "1.0"},
        {"Value": 50.0, "SampleDepth_m": "0.0 - 2.0"},
        {"Value": 400.0, "SampleDepth_m": "30.0"},
        {"Value": None, "SampleDepth_m": "1.0"},
    ]
    assert colour_of(rows) == 45
    assert secchi_of([{"Arvo": "3.80000"}, {"Arvo": "2.0"}, {"Arvo": None}]) == 2.9
    assert colour_of([]) is None


@pytest.mark.parametrize(
    ("quality", "expected"),
    [
        (WaterQuality(colour=12, secchi=2.0), "clear"),
        (WaterQuality(colour=46, secchi=2.6), "brown"),
        (WaterQuality(colour=120, secchi=0.9), "dark"),
        (WaterQuality(colour=43, secchi=0.6), "turbid"),
        (WaterQuality(lake_type="Matalat runsashumuksiset järvet (MRh)"), "dark"),
        (WaterQuality(lake_type="Suuret vähähumuksiset järvet (SVh)"), "clear"),
        (WaterQuality(lake_type="Pienet humusjärvet (Ph)"), "brown"),
        (WaterQuality(lake_type="Runsasravinteiset järvet (Rr)"), None),
        (WaterQuality(secchi=3.0), "clear"),
        (WaterQuality(secchi=1.5), "brown"),
        (WaterQuality(secchi=1.1), "dark"),
        (WaterQuality(), None),
    ],
)
def test_water_class(quality: WaterQuality, expected: str | None) -> None:
    """Measurements first, then the lake type; nothing is invented."""
    assert quality.water_class == expected


@pytest.mark.real_clients
async def test_vesla(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """One lake is found and its readings are combined."""
    aioclient_mock.get(f"{VESLA_URL}/Site_Wide", json={"value": SITES})
    aioclient_mock.get(
        f"{VESLA_URL}/Result_Wide",
        json={"value": [{"Value": 46.0, "SampleDepth_m": "1.0"}]},
    )
    aioclient_mock.get(f"{VESLA_URL}/Paikka", json={"value": [{"J_Jarvi_Id": 20937}]})
    aioclient_mock.get(f"{VESLA_URL}/YmpHavainto", json={"value": [{"Arvo": "2.6"}]})
    client = VeslaClient(async_get_clientsession(hass))
    result = await client.async_get("Näsijärvi", 61.6, 23.77, 30, 2026)
    assert result == WaterQuality("Näsijärvi", "Suuret humusjärvet (Sh)", 46, 2.6)
    queries = [call[1].query["$filter"] for call in aioclient_mock.mock_calls]
    assert "startswith(Lake,'Näsijärvi')" in queries[0]
    assert "2016-01-01" in queries[1]
    assert "J_Jarvi_Id eq 20937" in queries[3]


@pytest.mark.real_clients
async def test_vesla_unknown_lake(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A lake without sites is an empty answer, not an error."""
    aioclient_mock.get(f"{VESLA_URL}/Site_Wide", json={"value": []})
    client = VeslaClient(async_get_clientsession(hass))
    assert await client.async_get("O'Lampi", 61.6, 23.77, 3, 2026) == WaterQuality()
    assert "O''Lampi" in aioclient_mock.mock_calls[0][1].query["$filter"]


@pytest.mark.real_clients
@pytest.mark.parametrize("answer", [{"status": 500}, {"json": {"odata.error": {}}}])
async def test_vesla_errors_hide_the_place(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, answer: dict
) -> None:
    """Error texts never hold the address, which has coordinates."""
    aioclient_mock.get(f"{VESLA_URL}/Site_Wide", **answer)
    client = VeslaClient(async_get_clientsession(hass))
    with pytest.raises(SuomenkalatError) as err:
        await client.async_get(None, 61.6, 23.77, 3, 2026)
    assert "61.6" not in str(err.value)
    assert "http" not in str(err.value)
