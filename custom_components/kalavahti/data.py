"""Shared, cached data for all Kalavahti locations."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import (
    IceReading,
    Lake,
    Station,
    SuomenkalatClient,
    SuomenkalatError,
    SykeClient,
)
from .const import DOMAIN, LAKES_REFRESH, RESTRICTIONS_URL
from .rules import RULES_VERIFIED, changed_species

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}.lakes"
SIGNAL_RULES_UPDATED = f"{DOMAIN}_rules_updated"
ISSUE_RULES_CHANGED = "rules_source_changed"
ICE_REFRESH = timedelta(hours=12)
# Stations measure on the 10th, 20th and 30th; older readings are not trusted.
ICE_MAX_AGE = timedelta(days=14)


def shared_store(hass: HomeAssistant) -> Store[dict[str, Any]]:
    """The lake list, shared by all locations."""
    return Store(hass, STORAGE_VERSION, STORAGE_KEY)


def lakes_from_storage(rows: list[dict[str, Any]]) -> list[Lake]:
    """Rebuild the saved lakes. Slow: run it in an executor job."""
    return [Lake(**row) for row in rows]


def lakes_to_storage(lakes: list[Lake]) -> list[dict[str, Any]]:
    """JSON-safe copy of every lake. Slow: run it in an executor job."""
    return [asdict(lake) for lake in lakes]


class KalavahtiData:
    """Holds the lake register once for every config entry.

    The lake file is ~3 MB and Suomenkalat.fi asks clients to fetch it once
    and keep it, so it is cached in .storage and refreshed weekly.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialise the shared cache."""
        self.hass = hass
        self.client = SuomenkalatClient(async_get_clientsession(hass))
        self._store = shared_store(hass)
        self._lakes: list[Lake] | None = None
        self._lock = asyncio.Lock()
        self.rules_texts: dict[str, dict[str, str]] = {}
        self.rules_checked: str | None = None
        self.unsub_rules_timer: Callable[[], None] | None = None
        self._syke = SykeClient(async_get_clientsession(hass))
        self._stations: list[Station] | None = None
        self._stations_at: datetime | None = None
        self._ice: list[IceReading] = []
        self._ice_at: datetime | None = None
        self._ice_lock = asyncio.Lock()

    async def async_get_lakes(self) -> list[Lake]:
        """Return the lake list from memory, storage or the API."""
        async with self._lock:
            if self._lakes is not None:
                return self._lakes

            cached = await self._store.async_load()
            fetched_at = None
            if cached:
                fetched_at = dt_util.parse_datetime(cached.get("fetched_at", ""))
                self._lakes = await self.hass.async_add_executor_job(
                    lakes_from_storage, cached.get("lakes", [])
                )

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
                    "lakes": await self.hass.async_add_executor_job(
                        lakes_to_storage, lakes
                    ),
                }
            )
            return lakes

    async def async_get_stations(self) -> list[Station]:
        """SYKE water temperature stations, refreshed weekly. Empty on error."""
        now = dt_util.utcnow()
        if (
            self._stations is not None
            and self._stations_at
            and now - self._stations_at < LAKES_REFRESH
        ):
            return self._stations
        try:
            self._stations = await self._syke.async_get_stations()
            self._stations_at = now
        except SuomenkalatError as err:
            _LOGGER.debug("SYKE stations unavailable: %s", err)
            return self._stations or []
        return self._stations

    async def async_get_ice(self) -> list[IceReading]:
        """Recent ice readings of all stations, one request for every location."""
        async with self._ice_lock:
            now = dt_util.utcnow()
            oldest = (now - ICE_MAX_AGE).date().isoformat()
            if self._ice_at is None or now - self._ice_at >= ICE_REFRESH:
                try:
                    self._ice = await self._syke.async_get_ice(oldest)
                    self._ice_at = now
                except SuomenkalatError as err:
                    _LOGGER.debug("Ice readings unavailable: %s", err)
            return [r for r in self._ice if r.measured >= oldest]

    async def async_refresh_rules(self, *_: Any) -> None:
        """Fetch the API's rule texts and flag changes against the coded table.

        The coded table works without the API, so a failed fetch only keeps
        the previous texts.
        """
        try:
            payload = await self.client.async_get_rules()
        except SuomenkalatError as err:
            _LOGGER.debug("Rules refresh failed: %s", err)
            return

        rows = [row for row in payload["data"] if isinstance(row, dict)]
        self.rules_texts = {
            row["slug"]: {
                "pyyntimitta": row.get("pyyntimitta", ""),
                "rauhoitusaika": row.get("rauhoitusaika", ""),
                "url": row.get("url", ""),
            }
            for row in rows
            if "slug" in row
        }
        sources = payload.get("lahteet") or [{}]
        self.rules_checked = sources[0].get("tarkistettu")

        changed = changed_species(rows)
        if changed:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_RULES_CHANGED,
                is_fixable=False,
                is_persistent=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_RULES_CHANGED,
                translation_placeholders={
                    "species": ", ".join(changed),
                    "verified": RULES_VERIFIED,
                    "checked": self.rules_checked or "?",
                    "restrictions_url": RESTRICTIONS_URL,
                },
                learn_more_url="https://github.com/PilcQ/ha-kalavahti/issues",
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_RULES_CHANGED)

        async_dispatcher_send(self.hass, SIGNAL_RULES_UPDATED)


def get_data(hass: HomeAssistant) -> KalavahtiData:
    """Return the shared data object, creating it on first use."""
    data: KalavahtiData | None = hass.data.get(DOMAIN)
    if data is None:
        data = hass.data[DOMAIN] = KalavahtiData(hass)
    return data
