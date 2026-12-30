"""Tests for the shared lake list and its saved copy."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest

from custom_components.kalavahti.api import SuomenkalatError
from custom_components.kalavahti.const import LAKES_REFRESH
from custom_components.kalavahti.data import (
    STORAGE_KEY,
    KalavahtiData,
    lakes_to_storage,
)

from .conftest import LAKES

CLIENT = "custom_components.kalavahti.api.SuomenkalatClient.async_get_lakes"


async def _save(hass: HomeAssistant, hass_storage, age: timedelta) -> None:
    hass_storage[STORAGE_KEY] = {
        "version": 1,
        "key": STORAGE_KEY,
        "data": {
            "fetched_at": (dt_util.utcnow() - age).isoformat(),
            "lakes": await hass.async_add_executor_job(lakes_to_storage, LAKES),
        },
    }


async def test_downloaded_lakes_are_saved_and_reused(
    hass: HomeAssistant, hass_storage
) -> None:
    """The saved copy gives the same lakes back without a new download."""
    with patch(CLIENT, new=AsyncMock(return_value=LAKES)) as download:
        assert await KalavahtiData(hass).async_get_lakes() == LAKES
        assert len(hass_storage[STORAGE_KEY]["data"]["lakes"]) == len(LAKES)
        # A new object has an empty memory, as after a restart.
        assert await KalavahtiData(hass).async_get_lakes() == LAKES
    download.assert_awaited_once()


async def test_stale_copy_is_used_when_download_fails(
    hass: HomeAssistant, hass_storage
) -> None:
    """An old saved copy is better than nothing."""
    await _save(hass, hass_storage, LAKES_REFRESH + timedelta(days=1))
    with patch(CLIENT, new=AsyncMock(side_effect=SuomenkalatError)) as download:
        assert await KalavahtiData(hass).async_get_lakes() == LAKES
    download.assert_awaited_once()


async def test_no_copy_and_no_download(hass: HomeAssistant, hass_storage) -> None:
    """Without either source the error reaches the caller."""
    with (
        patch(CLIENT, new=AsyncMock(side_effect=SuomenkalatError)),
        pytest.raises(SuomenkalatError),
    ):
        await KalavahtiData(hass).async_get_lakes()
