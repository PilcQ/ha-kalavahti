"""Client for the Suomenkalat.fi open JSON API (CC BY 4.0)."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import aiohttp

from .const import API_BASE

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=60)


class SuomenkalatError(Exception):
    """Raised when the API cannot be reached or returns bad data."""


@dataclass(frozen=True, slots=True)
class Lake:
    """A lake from the SYKE lake register, as served by Suomenkalat.fi."""

    name: str
    municipality: str
    latitude: float
    longitude: float
    area_ha: float | None
    depth_max: float | None
    depth_mean: float | None

    @property
    def key(self) -> str:
        """Stable identifier: name and municipality together are unique enough."""
        return f"{self.name}|{self.municipality}"

    @property
    def label(self) -> str:
        """Human readable label for selectors."""
        area = f", {self.area_ha:g} ha" if self.area_ha else ""
        return f"{self.name} ({self.municipality}{area})"

    @classmethod
    def from_api(cls, row: dict[str, Any]) -> Lake:
        """Build a lake from one API row."""
        return cls(
            name=str(row["nimi"]),
            municipality=str(row.get("kunta") or ""),
            latitude=float(row["leveysaste"]),
            longitude=float(row["pituusaste"]),
            area_ha=_float_or_none(row.get("ha")),
            depth_max=_float_or_none(row.get("syvyys_max")),
            depth_mean=_float_or_none(row.get("syvyys_keski")),
        )


def _float_or_none(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_lakes(
    lakes: list[Lake], latitude: float, longitude: float, limit: int
) -> list[tuple[Lake, float]]:
    """Return the closest lakes with their distance in km."""
    with_distance = [
        (lake, haversine_km(latitude, longitude, lake.latitude, lake.longitude))
        for lake in lakes
    ]
    with_distance.sort(key=lambda item: item[1])
    return with_distance[:limit]


def search_lakes(lakes: list[Lake], query: str, limit: int) -> list[Lake]:
    """Find lakes whose name or municipality matches the query, biggest first."""
    q = query.strip().casefold()
    if not q:
        return []
    starts: list[Lake] = []
    contains: list[Lake] = []
    for lake in lakes:
        name = lake.name.casefold()
        if name.startswith(q):
            starts.append(lake)
        elif q in name or q == lake.municipality.casefold():
            contains.append(lake)

    def by_area(lake: Lake) -> float:
        return -(lake.area_ha or 0)

    return (sorted(starts, key=by_area) + sorted(contains, key=by_area))[:limit]


class SuomenkalatClient:
    """Fetch endpoints from suomenkalat.fi/api/v1."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialise with Home Assistant's shared session."""
        self._session = session

    async def _get(self, endpoint: str) -> dict[str, Any]:
        url = f"{API_BASE}/{endpoint}.json"
        try:
            async with self._session.get(url, timeout=REQUEST_TIMEOUT) as resp:
                resp.raise_for_status()
                payload = await resp.json(content_type=None)
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise SuomenkalatError(f"Fetching {url} failed: {err}") from err
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise SuomenkalatError(f"Unexpected response from {url}")
        return payload

    async def async_get_lakes(self) -> list[Lake]:
        """Return all ~29 600 lakes."""
        payload = await self._get("jarvet")
        lakes: list[Lake] = []
        for row in payload["data"]:
            try:
                lakes.append(Lake.from_api(row))
            except (KeyError, TypeError, ValueError):
                continue
        if not lakes:
            raise SuomenkalatError("Lake list was empty")
        return lakes

    async def async_get_rules(self) -> dict[str, Any]:
        """Return the national size limits and closed seasons with metadata."""
        return await self._get("saannot")
