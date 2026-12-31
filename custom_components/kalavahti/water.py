"""Water colour and clarity of a lake, from SYKE's water quality register VESLA.

The register is open data (CC BY 4.0). For one lake Kalavahti reads the lake
type, the colour number (mg Pt/l, tells how much humus there is) and the Secchi
depth. Most small lakes have no measurements, so every value can be missing.
"""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass
import json
import math
import re
from statistics import median
from typing import Any

import aiohttp

from .api import REQUEST_TIMEOUT, SuomenkalatError, error_text, haversine_km

VESLA_URL = "https://rajapinnat.ymparisto.fi/api/vesla/2.0/odata"
SECCHI_DEPTH = 4  # YmpSuure_Id
COLOUR = "CNR"  # AnalyteCode
SURFACE_M = 2.0
YEARS_BACK = 10

CLEAR, BROWN, DARK, TURBID = "clear", "brown", "dark", "turbid"
WATER_CLASSES = [CLEAR, BROWN, DARK, TURBID]


@dataclass(frozen=True, slots=True)
class WaterQuality:
    """What is known about a lake's water. All empty when nothing is known."""

    lake: str | None = None
    lake_type: str | None = None
    colour: float | None = None  # mg Pt/l
    secchi: float | None = None  # m
    max_depth: float | None = None  # m, from the lake list

    @property
    def water_class(self) -> str | None:
        """Clear, brown, dark or turbid water. None when nothing is known."""
        if self.secchi is not None and self.secchi < 1 and (self.colour or 0) < 90:
            return TURBID  # little humus but still murky: clay or algae
        if self.colour is not None:
            return CLEAR if self.colour < 30 else BROWN if self.colour < 90 else DARK
        kind = (self.lake_type or "").casefold()
        if "runsashumuks" in kind:
            return DARK
        if "vähähumuks" in kind:
            return CLEAR
        if "humus" in kind:
            return BROWN
        if self.secchi is not None:
            return (
                CLEAR if self.secchi >= 2.3 else BROWN if self.secchi >= 1.3 else DARK
            )
        return None

    def to_storage(self) -> dict[str, Any]:
        """JSON-safe copy."""
        return asdict(self)


def plain_name(name: str | None) -> str:
    """Lake name without the register's water level, "Näsijärvi (N60 95.40)x1"."""
    return re.sub(r"\s*\(.*$", "", name or "").strip()


def pick_lake(
    rows: list[dict[str, Any]],
    name: str | None,
    latitude: float,
    longitude: float,
    max_km: float,
) -> tuple[int, str, str, str | None] | None:
    """The nearest sampling site's lake: (site id, lake code, name, type).

    With a name only lakes of exactly that name count. One lake has many sites,
    and a few of them carry the type of a river, so the type is looked up from
    all sites of the chosen lake.
    """
    wanted = plain_name(name).casefold()
    best: tuple[float, dict[str, Any]] | None = None
    for row in rows:
        try:
            km = haversine_km(
                latitude,
                longitude,
                float(row["CoordEUREFFIN_WGS84_Lat"]),
                float(row["CoordEUREFFIN_WGS84_Long"]),
            )
        except (KeyError, TypeError, ValueError):
            continue
        if not row.get("LakeCode") or not row.get("Lake") or km > max_km:
            continue
        if wanted and plain_name(row["Lake"]).casefold() != wanted:
            continue
        if best is None or km < best[0]:
            best = (km, row)
    if best is None:
        return None
    code = best[1]["LakeCode"]
    kind = next(
        (
            row["WaterbodyType"]
            for row in rows
            if row.get("LakeCode") == code
            and "järvet" in (row.get("WaterbodyType") or "")
        ),
        None,
    )
    return int(best[1]["Site_Id"]), code, plain_name(best[1]["Lake"]), kind


def _median(values: list[float], digits: int) -> float | None:
    return round(median(values), digits) if values else None


def colour_of(rows: list[dict[str, Any]]) -> float | None:
    """Median colour number of the surface samples."""
    values = []
    for row in rows:
        try:
            # The depth can also be a range, "0.0 - 2.0".
            depth = float(str(row.get("SampleDepth_m") or "0").split("-")[0])
            if depth <= SURFACE_M:
                values.append(float(row["Value"]))
        except (KeyError, TypeError, ValueError):
            continue
    return _median(values, 0)


def secchi_of(rows: list[dict[str, Any]]) -> float | None:
    """Median Secchi depth in metres."""
    values = []
    for row in rows:
        try:
            values.append(float(row["Arvo"]))
        except (KeyError, TypeError, ValueError):
            continue
    return _median(values, 1)


class VeslaClient:
    """Read one lake's water quality."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialise with Home Assistant's shared session."""
        self._session = session

    async def _get(self, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        try:
            async with self._session.get(
                f"{VESLA_URL}/{path}", params=params, timeout=REQUEST_TIMEOUT
            ) as resp:
                resp.raise_for_status()
                payload = await asyncio.to_thread(json.loads, await resp.read())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SuomenkalatError(f"VESLA request failed: {error_text(err)}") from None
        rows = payload.get("value") if isinstance(payload, dict) else None
        if not isinstance(rows, list):
            raise SuomenkalatError("Unexpected response from VESLA")
        return rows

    async def async_get(
        self,
        name: str | None,
        latitude: float,
        longitude: float,
        max_km: float,
        year: int,
    ) -> WaterQuality:
        """Type, colour and Secchi depth of the lake at a place."""
        d_lat = max_km / 111
        d_lon = d_lat / math.cos(math.radians(latitude))
        lat, lon = "CoordEUREFFIN_WGS84_Lat", "CoordEUREFFIN_WGS84_Long"
        where = [
            "EnvironmentType eq 'Lake'",
            f"{lat} ge {latitude - d_lat:.4f}M",
            f"{lat} le {latitude + d_lat:.4f}M",
            f"{lon} ge {longitude - d_lon:.4f}M",
            f"{lon} le {longitude + d_lon:.4f}M",
        ]
        if plain := plain_name(name).replace("'", "''"):
            where.append(f"startswith(Lake,'{plain}')")
        sites = await self._get(
            "Site_Wide",
            {
                "$filter": " and ".join(where),
                "$select": f"Site_Id,Lake,LakeCode,WaterbodyType,{lat},{lon}",
                "$top": "1000",
            },
        )
        found = await asyncio.to_thread(
            pick_lake, sites, name, latitude, longitude, max_km
        )
        if found is None:
            return WaterQuality()
        site_id, code, lake, kind = found
        since = f"{year - YEARS_BACK}-01-01T00:00:00"
        colours = await self._get(
            "Result_Wide",
            {
                "$filter": f"AnalyteCode eq '{COLOUR}' and Site_Wide/LakeCode eq "
                f"'{code}' and Time ge datetimeoffset'{since}Z'",
                "$select": "Value,SampleDepth_m",
                "$orderby": "Time desc",
                "$top": "500",
            },
        )
        places = await self._get(
            "Paikka",
            {"$filter": f"Paikka_Id eq {site_id}", "$select": "J_Jarvi_Id"},
        )
        secchi: list[dict[str, Any]] = []
        if places and (lake_id := places[0].get("J_Jarvi_Id")):
            # Open water season only: snow and ice make the winter readings odd.
            secchi = await self._get(
                "YmpHavainto",
                {
                    "$filter": f"YmpSuure_Id eq {SECCHI_DEPTH} and "
                    f"Naytteenotto/Paikka/J_Jarvi_Id eq {int(lake_id)} and "
                    f"Naytteenotto/Aika ge datetime'{since}' and "
                    "month(Naytteenotto/Aika) ge 6 and month(Naytteenotto/Aika) le 9",
                    "$select": "Arvo",
                    "$top": "1000",
                },
            )
        return WaterQuality(
            lake=lake,
            lake_type=kind,
            colour=await asyncio.to_thread(colour_of, colours),
            secchi=await asyncio.to_thread(secchi_of, secchi),
        )
