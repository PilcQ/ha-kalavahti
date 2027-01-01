"""Client for the Suomenkalat.fi open JSON API (CC BY 4.0)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import json
import math
import re
from typing import Any

import aiohttp

from .const import API_BASE

# A server that does not answer is given up in 10 s, a slow answer in 30 s.
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30, sock_connect=10)
# The 3 MB lake list and the slow water quality register.
SLOW_TIMEOUT = aiohttp.ClientTimeout(total=60, sock_connect=10)


_UNNAMED = re.compile(r"^\d{7} \d{7}$")


def error_text(err: BaseException) -> str:
    """A failed request without its address, which can hold coordinates."""
    if isinstance(err, aiohttp.ClientResponseError):
        return f"HTTP {err.status}"
    return type(err).__name__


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
        """Unique identifier; one municipality can have several lakes of a name."""
        return (
            f"{self.name}|{self.municipality}|{self.latitude:.4f},{self.longitude:.4f}"
        )

    @property
    def unnamed(self) -> bool:
        """SYKE names unnamed ponds by their coordinates, e.g. "6738953 2542275"."""
        return bool(_UNNAMED.match(self.name))

    @property
    def display_name(self) -> str:
        """Name for people."""
        return "Nimetön lampi" if self.unnamed else self.name

    @property
    def label(self) -> str:
        """Human readable label for selectors."""
        area = f", {self.area_ha:g} ha" if self.area_ha else ""
        return f"{self.display_name} ({self.municipality}{area})"

    @property
    def radius_km(self) -> float:
        """Radius of a circle with the lake's area, to estimate shore distance."""
        return math.sqrt((self.area_ha or 0) / 100 / math.pi)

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


def shore_km(lake: Lake, latitude: float, longitude: float) -> float:
    """Rough distance to the shore: centre distance minus the lake's radius."""
    centre = haversine_km(latitude, longitude, lake.latitude, lake.longitude)
    return max(0.0, centre - lake.radius_km)


def nearest_lakes(
    lakes: list[Lake],
    latitude: float,
    longitude: float,
    limit: int,
    big_ha: float = 100,
    big_within_km: float = 20,
    big_limit: int = 5,
) -> list[tuple[Lake, float]]:
    """Closest named lakes by shore distance, plus big lakes a bit further away.

    Small ponds crowd out big lakes whose centre is far even when the shore is
    near, so up to `big_limit` lakes of at least `big_ha` within `big_within_km`
    are always offered too. Unnamed ponds are left out.
    """
    named = [
        (lake, shore_km(lake, latitude, longitude))
        for lake in lakes
        if not lake.unnamed
    ]
    named.sort(key=lambda item: item[1])
    chosen = named[:limit]
    keys = {lake.key for lake, _ in chosen}
    big = [
        item
        for item in named[limit:]
        if (item[0].area_ha or 0) >= big_ha and item[1] <= big_within_km
    ][:big_limit]
    chosen.extend(item for item in big if item[0].key not in keys)
    chosen.sort(key=lambda item: item[1])
    return chosen


def search_lakes(lakes: list[Lake], query: str, limit: int) -> list[Lake]:
    """Find lakes whose name or municipality matches the query, biggest first."""
    q = query.strip().casefold()
    if not q:
        return []
    starts: list[Lake] = []
    contains: list[Lake] = []
    for lake in lakes:
        if lake.unnamed:
            continue
        name = lake.name.casefold()
        if name.startswith(q):
            starts.append(lake)
        elif q in name or q == lake.municipality.casefold():
            contains.append(lake)

    def by_area(lake: Lake) -> float:
        return -(lake.area_ha or 0)

    return (sorted(starts, key=by_area) + sorted(contains, key=by_area))[:limit]


def parse_lakes(rows: list[dict[str, Any]]) -> list[Lake]:
    """Every valid lake of the 3 MB list. Slow: run it in an executor job."""
    lakes: list[Lake] = []
    for row in rows:
        try:
            lakes.append(Lake.from_api(row))
        except (KeyError, TypeError, ValueError):
            continue
    return lakes


class SuomenkalatClient:
    """Fetch endpoints from suomenkalat.fi/api/v1."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialise with Home Assistant's shared session."""
        self._session = session

    async def _get(
        self, endpoint: str, timeout: aiohttp.ClientTimeout = REQUEST_TIMEOUT
    ) -> dict[str, Any]:
        url = f"{API_BASE}/{endpoint}.json"
        try:
            async with self._session.get(url, timeout=timeout) as resp:
                resp.raise_for_status()
                payload = await asyncio.to_thread(json.loads, await resp.read())
        except (TimeoutError, aiohttp.ClientError, ValueError) as err:
            raise SuomenkalatError(
                f"Fetching {url} failed: {error_text(err)}"
            ) from None
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise SuomenkalatError(f"Unexpected response from {url}")
        return payload

    async def async_get_lakes(self) -> list[Lake]:
        """Return all ~29 600 lakes."""
        payload = await self._get("jarvet", SLOW_TIMEOUT)
        lakes = await asyncio.to_thread(parse_lakes, payload["data"])
        if not lakes:
            raise SuomenkalatError("Lake list was empty")
        return lakes

    async def async_get_rules(self) -> dict[str, Any]:
        """Return the national size limits and closed seasons with metadata."""
        return await self._get("saannot")


# --- Weather: Open-Meteo (no key, CC BY 4.0) ---------------------------------

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


@dataclass(frozen=True, slots=True)
class HourlyWeather:
    """Hourly weather series, timestamps in UTC seconds."""

    times: list[int]
    pressure: list[float | None]  # surface pressure, hPa
    wind_speed: list[float | None]  # m/s
    wind_direction: list[float | None]  # degrees
    temperature: list[float | None]  # °C


class OpenMeteoClient:
    """Fetch hourly weather for a point."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialise with Home Assistant's shared session."""
        self._session = session

    async def async_get_hourly(
        self, latitude: float, longitude: float
    ) -> HourlyWeather:
        """Yesterday, today and tomorrow, hour by hour."""
        params = {
            "latitude": f"{latitude:.4f}",
            "longitude": f"{longitude:.4f}",
            "hourly": "surface_pressure,wind_speed_10m,wind_direction_10m,temperature_2m",
            "wind_speed_unit": "ms",
            "timeformat": "unixtime",
            "timezone": "UTC",
            "past_days": "1",
            "forecast_days": "3",
        }
        try:
            async with self._session.get(
                OPEN_METEO_URL, params=params, timeout=REQUEST_TIMEOUT
            ) as resp:
                resp.raise_for_status()
                payload = await asyncio.to_thread(json.loads, await resp.read())
            hourly = payload["hourly"]
            return HourlyWeather(
                times=[int(t) for t in hourly["time"]],
                pressure=list(hourly["surface_pressure"]),
                wind_speed=list(hourly["wind_speed_10m"]),
                wind_direction=list(hourly["wind_direction_10m"]),
                temperature=list(hourly["temperature_2m"]),
            )
        except (
            aiohttp.ClientError,
            TimeoutError,
            ValueError,
            KeyError,
            TypeError,
        ) as err:
            raise SuomenkalatError(
                f"Open-Meteo request failed: {error_text(err)}"
            ) from None


# --- Water temperature: SYKE hydrology API (CC BY 4.0) -----------------------

SYKE_URL = "https://rajapinnat.ymparisto.fi/api/Hydrologiarajapinta/1.1/odata"
SUURE_SURFACE_WATER_TEMP = 11
# Limits for one answer in many pages, so that a broken link cannot loop.
SYKE_TIMEOUT = 30  # seconds, all pages together
SYKE_MAX_PAGES = 20
# Lippu_Id of an ice row says what was measured.
ICE_TOTAL = 41  # total thickness, cm
ICE_WEAK = 43  # ice in sight, but too weak to walk on and measure
ICE_CLEAR = 113  # thickness of the clear (steel) ice, cm


@dataclass(frozen=True, slots=True)
class Station:
    """A SYKE surface water temperature station."""

    id: int
    name: str
    latitude: float
    longitude: float


@dataclass(frozen=True, slots=True)
class IceReading:
    """Latest ice observation of one SYKE station."""

    station: Station
    measured: str  # ISO date
    thickness: int | None  # cm; None when the ice was too weak to measure
    clear_ice: int | None  # cm, part of the thickness
    weak: bool


def ddmmss_to_degrees(value: Any) -> float:
    """SYKE gives coordinates as DDMMSS integers, e.g. 633838 = 63°38'38"."""
    v = int(value)
    return v // 10000 + (v // 100 % 100) / 60 + (v % 100) / 3600


class SykeClient:
    """Surface water temperatures from SYKE."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialise with Home Assistant's shared session."""
        self._session = session

    async def _get(self, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        url = f"{SYKE_URL}/{path}"
        rows: list[dict[str, Any]] = []
        try:
            async with asyncio.timeout(SYKE_TIMEOUT):
                for _ in range(SYKE_MAX_PAGES):
                    async with self._session.get(
                        url, params=params, timeout=REQUEST_TIMEOUT
                    ) as resp:
                        resp.raise_for_status()
                        payload = await asyncio.to_thread(json.loads, await resp.read())
                    page = payload.get("value") if isinstance(payload, dict) else None
                    if not isinstance(page, list):
                        raise SuomenkalatError("Unexpected response from SYKE")
                    rows.extend(page)
                    url = payload.get("odata.nextLink") or ""
                    if not url:
                        return rows
                    params = {}
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SuomenkalatError(f"SYKE request failed: {error_text(err)}") from None
        raise SuomenkalatError("SYKE answer has too many pages")

    async def async_get_stations(self) -> list[Station]:
        """Every station that measures surface water temperature."""
        rows = await self._get(
            "Paikka",
            {
                "$filter": f"Suure_Id eq {SUURE_SURFACE_WATER_TEMP}",
                "$select": "Paikka_Id,Nimi,KoordLat,KoordLong",
            },
        )
        stations: list[Station] = []
        for row in rows:
            try:
                stations.append(
                    Station(
                        id=int(row["Paikka_Id"]),
                        name=str(row["Nimi"]).strip(),
                        latitude=ddmmss_to_degrees(row["KoordLat"]),
                        longitude=ddmmss_to_degrees(row["KoordLong"]),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return stations

    async def async_get_latest(self, station_id: int) -> tuple[str, float] | None:
        """Latest (time, °C) for a station, or None."""
        rows = await self._get(
            "LampoPintavesi",
            {
                "$filter": f"Paikka_Id eq {int(station_id)}",
                "$orderby": "Aika desc",
                "$top": "1",
            },
        )
        if not rows:
            return None
        try:
            return str(rows[0]["Aika"]), float(rows[0]["Arvo"])
        except (KeyError, TypeError, ValueError):
            return None

    async def async_get_ice(self, since: str) -> list[IceReading]:
        """Latest ice observation of every station since an ISO date."""
        kinds = " or ".join(
            f"Lippu_Id eq {kind}" for kind in (ICE_TOTAL, ICE_WEAK, ICE_CLEAR)
        )
        rows = await self._get(
            "Jaanpaksuus",
            {
                "$filter": f"Aika ge datetime'{since}T00:00:00' and ({kinds})",
                "$expand": "Paikka",
            },
        )
        return await asyncio.to_thread(parse_ice, rows)


def parse_ice(rows: list[dict[str, Any]]) -> list[IceReading]:
    """Combine the rows of each station's newest day. Run in an executor job."""
    newest: dict[int, tuple[str, dict[int, int], dict[str, Any]]] = {}
    for row in rows:
        try:
            station_id = int(row["Paikka_Id"])
            day = str(row["Aika"])[:10]
            kind, value = int(row["Lippu_Id"]), int(row["Arvo"])
            place = row["Paikka"]
        except (KeyError, TypeError, ValueError):
            continue
        known = newest.get(station_id)
        if known is None or day > known[0]:
            newest[station_id] = (day, {kind: value}, place)
        elif day == known[0]:
            known[1][kind] = value

    readings: list[IceReading] = []
    for station_id, (day, values, place) in newest.items():
        thickness = values.get(ICE_TOTAL)
        weak = ICE_WEAK in values
        if thickness is None and not weak:
            continue
        try:
            station = Station(
                id=station_id,
                name=str(place["Nimi"]).strip(),
                latitude=ddmmss_to_degrees(place["KoordLat"]),
                longitude=ddmmss_to_degrees(place["KoordLong"]),
            )
        except (KeyError, TypeError, ValueError):
            continue
        readings.append(
            IceReading(
                station, day, None if weak else thickness, values.get(ICE_CLEAR), weak
            )
        )
    return readings
