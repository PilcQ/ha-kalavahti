"""Shared fixtures."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
import functools
import importlib
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.kalavahti.api import Lake

LAKES = [
    Lake("Saimaa", "Taipalsaari", 61.3377, 28.11575, 137703, 85.81, 10.8),
    Lake("Pyhäjärvi", "Tampere", 61.48, 23.70, 12300, 45.0, 7.0),
    Lake("Pyhäjärvi", "Säkylä", 61.0, 22.3, 15500, 26.0, 5.4),
    Lake("Näsijärvi", "Tampere", 61.6, 23.75, 25600, 65.0, 14.0),
    Lake("Lammi", "Hämeenlinna", 61.08, 25.0, 3.0, None, None),
]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom integrations in all tests."""
    return


@pytest.fixture
def mock_lakes() -> Generator[AsyncMock]:
    """Serve a small lake list instead of the 3 MB API file."""
    with patch(
        "custom_components.kalavahti.data.KalavahtiData.async_get_lakes",
        new=AsyncMock(return_value=LAKES),
    ) as mock:
        yield mock


def rules_payload(**overrides: tuple[str, str]) -> dict:
    """An API response matching the coded table, with optional overrides."""
    from custom_components.kalavahti.rules import API_TEXT_AT_VERIFY, NO_SEASON, NO_SIZE

    texts = {**API_TEXT_AT_VERIFY, **overrides}
    data = [
        {
            "slug": slug,
            "nimi": slug.title(),
            "pyyntimitta": size,
            "rauhoitusaika": season,
            "url": f"https://suomenkalat.fi/kalalajit/{slug}/",
        }
        for slug, (size, season) in texts.items()
    ]
    data.append(
        {
            "slug": "ahven",
            "nimi": "Ahven",
            "pyyntimitta": NO_SIZE,
            "rauhoitusaika": NO_SEASON,
        }
    )
    return {
        "api": "v1",
        "lahteet": [{"nimi": "VNa 1360/2015", "tarkistettu": "25.7.2026"}],
        "data": data,
    }


@pytest.fixture(autouse=True)
def mock_rules_api(request: pytest.FixtureRequest) -> Generator[AsyncMock | None]:
    """Never hit the network for rules."""
    if request.node.get_closest_marker("real_clients"):
        yield None
        return
    with patch(
        "custom_components.kalavahti.api.SuomenkalatClient.async_get_rules",
        new=AsyncMock(return_value=rules_payload()),
    ) as mock:
        yield mock


def make_weather(start_ts: int, hours: int = 96, pressure_step: float = -0.5):
    """Hourly weather where pressure falls slowly and wind is light."""
    from custom_components.kalavahti.api import HourlyWeather

    return HourlyWeather(
        times=[start_ts + 3600 * i for i in range(hours)],
        pressure=[1010 + pressure_step * i for i in range(hours)],
        wind_speed=[3.0] * hours,
        wind_direction=[180.0] * hours,
        temperature=[-2.0] * hours,
    )


@pytest.fixture(autouse=True)
def mock_weather_apis(
    request: pytest.FixtureRequest,
) -> Generator[dict[str, AsyncMock] | None]:
    """Never hit Open-Meteo or SYKE."""
    if request.node.get_closest_marker("real_clients"):
        yield None
        return
    from datetime import UTC, datetime

    from custom_components.kalavahti.api import Station

    start = int(datetime(2026, 12, 15, tzinfo=UTC).timestamp())
    with (
        patch(
            "custom_components.kalavahti.api.OpenMeteoClient.async_get_hourly",
            new=AsyncMock(return_value=make_weather(start)),
        ) as weather,
        patch(
            "custom_components.kalavahti.api.SykeClient.async_get_stations",
            new=AsyncMock(
                return_value=[Station(1658, "Pielinen, Nurmes", 61.52, 24.02)]
            ),
        ) as stations,
        patch(
            "custom_components.kalavahti.api.SykeClient.async_get_latest",
            new=AsyncMock(return_value=("2026-12-16T00:00:00", 1.5)),
        ) as latest,
        patch(
            "custom_components.kalavahti.api.SykeClient.async_get_ice",
            new=AsyncMock(return_value=[]),
        ) as ice,
    ):
        yield {
            "weather": weather,
            "stations": stations,
            "latest": latest,
            "ice": ice,
        }


SQUARE = {
    "type": "Polygon",
    "coordinates": [
        [[23.9, 61.4], [24.1, 61.4], [24.1, 61.6], [23.9, 61.6], [23.9, 61.4]]
    ],
}
RESTRICTION_GEOJSON = {
    "type": "FeatureCollection",
    "features": [
        {
            # Real property layout from avoin:kalastusrajoitus (16.12.2026).
            "type": "Feature",
            "id": "kalastusrajoitus.73803",
            "geometry": SQUARE,
            "properties": {
                "fid": 73803,
                "KIELLONTUNNUS": 3990,
                "KIELLONNIMI": "Ingarskilajoen vesistön kalastusrajoitus pyydyskalastuskielto",
                "KIELLONVOIMAANTULOPVM": "2023-05-09Z",
                "KIELLONPAATTYMISPVM": "2030-12-31Z",
                "KIELLONLISATIETO": "Pyydyskalastus kielletty.",
                "KIELLONVOIMASSAOLO": "Elinvoimakeskuksen kalastusrajoituspäätös (KalL 53 §), voimassa: 1.8-31.12",
                "KIELTOTYYPIT": "k11",
                "VIIMEISINPAIVITYS": "2026-01-13Z",
                "ONKOKIELTOKOKOVUODENVOIMASSA": "2",
            },
        },
        {
            "type": "Feature",
            "id": "kalastusrajoitus.73804",
            "geometry": {
                "type": "MultiPolygon",
                "coordinates": [
                    [[[30.0, 70.0], [30.1, 70.0], [30.1, 70.1], [30.0, 70.0]]]
                ],
            },
            "properties": {
                "KIELLONTUNNUS": 3990,
                "KIELLONNIMI": "Ingarskilajoen vesistön kalastusrajoitus pyydyskalastuskielto",
                "KIELLONVOIMASSAOLO": "Elinvoimakeskuksen kalastusrajoituspäätös (KalL 53 §), voimassa: 1.8-31.12",
            },
        },
    ],
}


@pytest.fixture(autouse=True)
def mock_restrictions_api(
    request: pytest.FixtureRequest,
) -> Generator[AsyncMock | None]:
    """Never hit the WFS; the default point (61.5, 24.0) is inside one area."""
    if request.node.get_closest_marker("real_clients"):
        yield None
        return
    from custom_components.kalavahti.restrictions import parse_features

    async def fake(lat: float, lon: float, km: float = 2.0):
        return parse_features(RESTRICTION_GEOJSON, lat, lon)

    with patch(
        "custom_components.kalavahti.restrictions.RestrictionClient.async_get",
        new=AsyncMock(side_effect=fake),
    ) as mock:
        yield mock


@pytest.fixture(autouse=True)
def mock_vesla(request: pytest.FixtureRequest) -> Generator[AsyncMock | None]:
    """Never hit SYKE's water quality register: a dark humic lake by default."""
    if request.node.get_closest_marker("real_clients"):
        yield None
        return
    from custom_components.kalavahti.water import WaterQuality

    with patch(
        "custom_components.kalavahti.water.VeslaClient.async_get",
        new=AsyncMock(
            return_value=WaterQuality(
                "Kyrösjärvi", "Runsashumuksiset järvet (Rh)", 95, 1.2
            )
        ),
    ) as mock:
        yield mock


# Slow parsing that must run in an executor thread, never in Home Assistant's event loop.
# Add every new parser here as "module used from.function".
PARSERS = [
    "custom_components.kalavahti.api.parse_lakes",
    "custom_components.kalavahti.api.parse_ice",
    "custom_components.kalavahti.config_flow.nearest_lakes",
    "custom_components.kalavahti.config_flow.search_lakes",
    "custom_components.kalavahti.data.lakes_from_storage",
    "custom_components.kalavahti.data.lakes_to_storage",
    "custom_components.kalavahti.restrictions.parse_features",
    "custom_components.kalavahti.water.colour_of",
    "custom_components.kalavahti.water.pick_lake",
    "custom_components.kalavahti.water.secchi_of",
]


def _only_outside_event_loop(func, name):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return func(*args, **kwargs)
        raise AssertionError(f"{name} ran in the event loop; use an executor job")

    return wrapper


@pytest.fixture(autouse=True)
def no_parsing_in_event_loop(monkeypatch):
    """Fail every test in which a parser blocks the event loop."""
    for name in PARSERS:
        module, _, attribute = name.rpartition(".")
        owner = importlib.import_module(module)
        guarded = _only_outside_event_loop(getattr(owner, attribute), name)
        monkeypatch.setattr(owner, attribute, guarded)
