"""Shared fixtures."""

from __future__ import annotations

from collections.abc import Generator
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
def mock_rules_api() -> Generator[AsyncMock]:
    """Never hit the network for rules."""
    with patch(
        "custom_components.kalavahti.api.SuomenkalatClient.async_get_rules",
        new=AsyncMock(return_value=rules_payload()),
    ) as mock:
        yield mock
