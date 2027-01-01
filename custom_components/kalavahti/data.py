"""Shared, cached data for all Kalavahti locations."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant, callback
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
# After a failure the other locations do not wait for the same service again.
SYKE_RETRY = timedelta(minutes=10)
LAKES_RETRY = timedelta(hours=1)
_NOW = datetime.min.replace(tzinfo=UTC)  # never fetched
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
        self._lakes_at: datetime | None = None
        self._lakes_tried: datetime | None = None
        self._lakes_task: asyncio.Task[list[Lake]] | None = None
        self._lock = asyncio.Lock()
        self.rules_texts: dict[str, dict[str, str]] = {}
        self.rules_checked: str | None = None
        self.unsub_rules_timer: Callable[[], None] | None = None
        self._syke = SykeClient(async_get_clientsession(hass))
        self._stations: list[Station] = []
        self._stations_next = _NOW
        self._stations_lock = asyncio.Lock()
        self._ice: list[IceReading] = []
        self._ice_next = _NOW
        self._ice_lock = asyncio.Lock()

    async def async_get_lakes(self) -> list[Lake]:
        """Return the lake list from memory, storage or the API.

        Only the very first use waits for the download. An old list is
        returned at once and renewed in the background.
        """
        async with self._lock:
            if self._lakes is None:
                await self._async_load_lakes()
        if not self._lakes:
            # Everyone who waits shares one download, and its failure.
            return await asyncio.shield(self._download_lakes())
        now = dt_util.utcnow()
        if (self._lakes_at is None or now - self._lakes_at > LAKES_REFRESH) and (
            self._lakes_tried is None or now - self._lakes_tried > LAKES_RETRY
        ):
            self._download_lakes()
        return self._lakes

    async def _async_load_lakes(self) -> None:
        """Read the saved list; a broken one counts as missing."""
        cached = await self._store.async_load()
        if not cached:
            return
        try:
            self._lakes_at = dt_util.parse_datetime(cached["fetched_at"])
            self._lakes = await self.hass.async_add_executor_job(
                lakes_from_storage, cached["lakes"]
            )
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.debug("Saved lake list ignored: %s", type(err).__name__)

    @callback
    def _download_lakes(self) -> asyncio.Task[list[Lake]]:
        """Start the download, or return the one already running."""
        if self._lakes_task is None or self._lakes_task.done():
            self._lakes_tried = dt_util.utcnow()
            self._lakes_task = self.hass.async_create_background_task(
                self._async_download_lakes(), f"{DOMAIN}_lakes_download"
            )
            self._lakes_task.add_done_callback(self._lakes_downloaded)
        return self._lakes_task

    @callback
    def _lakes_downloaded(self, task: asyncio.Task[list[Lake]]) -> None:
        if not task.cancelled() and (err := task.exception()):
            _LOGGER.debug("Lake list download failed: %s", err)

    async def _async_download_lakes(self) -> list[Lake]:
        lakes = await self.client.async_get_lakes()
        self._lakes, self._lakes_at = lakes, dt_util.utcnow()
        await self._store.async_save(
            {
                "fetched_at": self._lakes_at.isoformat(),
                "lakes": await self.hass.async_add_executor_job(
                    lakes_to_storage, lakes
                ),
            }
        )
        return lakes

    @callback
    def async_shutdown(self) -> None:
        """Stop a running download, so that it cannot save the list again."""
        if self._lakes_task:
            self._lakes_task.cancel()

    async def async_get_stations(self) -> list[Station]:
        """SYKE water temperature stations, refreshed weekly. Empty on error."""
        async with self._stations_lock:
            now = dt_util.utcnow()
            if now >= self._stations_next:
                try:
                    self._stations = await self._syke.async_get_stations()
                    self._stations_next = now + LAKES_REFRESH
                except SuomenkalatError as err:
                    _LOGGER.debug("SYKE stations unavailable: %s", err)
                    self._stations_next = dt_util.utcnow() + SYKE_RETRY
            return self._stations

    async def async_get_ice(self) -> list[IceReading]:
        """Recent ice readings of all stations, one request for every location."""
        async with self._ice_lock:
            now = dt_util.utcnow()
            oldest = (now - ICE_MAX_AGE).date().isoformat()
            if now >= self._ice_next:
                try:
                    self._ice = await self._syke.async_get_ice(oldest)
                    self._ice_next = now + ICE_REFRESH
                except SuomenkalatError as err:
                    _LOGGER.debug("Ice readings unavailable: %s", err)
                    self._ice_next = dt_util.utcnow() + SYKE_RETRY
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
