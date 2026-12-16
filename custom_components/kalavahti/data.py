"""Shared, cached data for all Kalavahti locations."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import Lake, SuomenkalatClient, SuomenkalatError
from .const import DOMAIN, LAKES_REFRESH

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.lakes"


class KalavahtiData:
    """Holds the lake register once for every config entry.

    The lake file is ~3 MB and Suomenkalat.fi asks clients to fetch it once
    and keep it, so it is cached in .storage and refreshed weekly.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialise the shared cache."""
        self.hass = hass
        self.client = SuomenkalatClient(async_get_clientsession(hass))
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._lakes: list[Lake] | None = None
        self._lock = asyncio.Lock()

    async def async_get_lakes(self) -> list[Lake]:
        """Return the lake list from memory, storage or the API."""
        async with self._lock:
            if self._lakes is not None:
                return self._lakes

            cached = await self._store.async_load()
            fetched_at = None
            if cached:
                fetched_at = dt_util.parse_datetime(cached.get("fetched_at", ""))
                self._lakes = [Lake(**row) for row in cached.get("lakes", [])]

            stale = fetched_at is None or dt_util.utcnow() - fetched_at > LAKES_REFRESH
            if self._lakes and not stale:
                return self._lakes

            try:
                lakes = await self.client.async_get_lakes()
            except SuomenkalatError:
                if self._lakes:
                    _LOGGER.warning("Lake list refresh failed, using cached copy")
                    return self._lakes
                raise

            self._lakes = lakes
            await self._store.async_save(
                {
                    "fetched_at": dt_util.utcnow().isoformat(),
                    "lakes": [asdict(lake) for lake in lakes],
                }
            )
            return lakes


def get_data(hass: HomeAssistant) -> KalavahtiData:
    """Return the shared data object, creating it on first use."""
    data: KalavahtiData | None = hass.data.get(DOMAIN)
    if data is None:
        data = hass.data[DOMAIN] = KalavahtiData(hass)
    return data
