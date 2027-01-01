"""Fishing restriction areas from the Ministry of Agriculture and Forestry.

Open WFS of kalastusrajoitus.fi (CC BY 4.0), layer `avoin:kalastusrajoitus`.
The layer covers bans and restrictions under the Fishing Act and ELY Centre
decisions, nature reserve bans, migratory fish waters, and regional closed
seasons and size limits that differ from the national rules.

Fields used (checked against live data 16.12.2026): KIELLONTUNNUS (id; one
restriction can have many polygons), KIELLONNIMI, KIELLONVOIMASSAOLO (bans
and their seasons as text), KIELLONLISATIETO, KIELLONVOIMAANTULOPVM,
KIELLONPAATTYMISPVM, VIIMEISINPAIVITYS. Geometry checks are done locally.
The request holds the fishing location, so it must always go over verified HTTPS.
"""

from __future__ import annotations

import asyncio
import calendar
from dataclasses import asdict, dataclass, replace
from datetime import date
import json
import math
import re
from typing import Any

import aiohttp

from .api import REQUEST_TIMEOUT, SuomenkalatError, error_text

# The official name avoinkara.mmm.fi is an alias of this host, but the
# certificate is valid only for this name.
WFS_URL = "https://avoinkara-mmm.ruokavirasto-awsa.com/geoserver/wfs"
LAYER = "avoin:kalastusrajoitus"
NEARBY_KM = 2.0
MAX_FEATURES = 200


@dataclass(frozen=True, slots=True)
class Rule:
    """One ban inside a restriction, e.g. "Pilkintäkielto (KalL 54 §)" 1.1–30.4."""

    name: str
    start: tuple[int, int]  # (day, month)
    end: tuple[int, int]

    def active(self, day: date) -> bool:
        """Is the seasonal window open on `day`."""
        d = (day.month, day.day)
        s = (self.start[1], self.start[0])
        e = (self.end[1], self.end[0])
        return s <= d <= e if s <= e else (d >= s or d <= e)

    @property
    def all_year(self) -> bool:
        """Covers the whole year."""
        return self.start == (1, 1) and self.end == (31, 12)

    def until(self, day: date) -> date | None:
        """Last day of the current window, None for all year."""
        if self.all_year or not self.active(day):
            return None
        end_md = (self.end[1], self.end[0])
        year = day.year if (day.month, day.day) <= end_md else day.year + 1
        last = calendar.monthrange(year, self.end[1])[1]  # source has e.g. 31.11
        return date(year, self.end[1], min(self.end[0], last))

    def label(self) -> str:
        """Readable season."""
        if self.all_year:
            return f"{self.name}, koko vuoden"
        return f"{self.name}, {self.start[0]}.{self.start[1]}.–{self.end[0]}.{self.end[1]}."


@dataclass(frozen=True, slots=True)
class Restriction:
    """One restriction (kielto) near a location, possibly many polygons."""

    id: str
    title: str
    rules: tuple[Rule, ...]
    text: str | None
    valid_from: date | None
    valid_to: date | None
    updated: date | None
    inside: bool
    distance_km: float

    def active(self, day: date) -> bool:
        """In force on `day`: within its validity and at least one season open."""
        if self.valid_from and day < self.valid_from:
            return False
        if self.valid_to and day > self.valid_to:
            return False
        return not self.rules or any(r.active(day) for r in self.rules)

    def active_rules(self, day: date) -> list[Rule]:
        """Bans whose season is open on `day`."""
        return [r for r in self.rules if r.active(day)]

    def as_dict(self, day: date) -> dict[str, Any]:
        """Compact form for state attributes."""
        active = self.active_rules(day)
        untils = [u for r in active if (u := r.until(day))]
        return {
            "id": self.id,
            "title": self.title,
            "type": ", ".join(dict.fromkeys(r.name for r in active)) or None,
            "rules": [r.label() for r in self.rules],
            "text": self.text,
            # Only when every open ban ends; an all-year ban means no end date.
            "until": max(untils).isoformat()
            if untils and len(untils) == len(active)
            else None,
            "valid_to": self.valid_to.isoformat() if self.valid_to else None,
            "updated": self.updated.isoformat() if self.updated else None,
            "inside": self.inside,
            "distance_km": round(self.distance_km, 2),
        }

    def to_storage(self) -> dict[str, Any]:
        """JSON-safe copy for .storage."""
        row = asdict(self)
        for key in ("valid_from", "valid_to", "updated"):
            row[key] = row[key].isoformat() if row[key] else None
        return row

    @classmethod
    def from_storage(cls, row: dict[str, Any]) -> Restriction:
        """Rebuild a restriction saved by `to_storage`."""
        return cls(
            **{
                **row,
                "rules": tuple(
                    Rule(r["name"], tuple(r["start"]), tuple(r["end"]))
                    for r in row["rules"]
                ),
                "valid_from": _parse_date(row["valid_from"]),
                "valid_to": _parse_date(row["valid_to"]),
                "updated": _parse_date(row["updated"]),
            }
        )


# --- property helpers ---------------------------------------------------------

_RULE_RE = re.compile(
    r"^\s*(?P<name>.+?),\s*voimassa:\s*"
    r"(?P<d1>\d{1,2})\.(?P<m1>\d{1,2})\.?\s*-\s*(?P<d2>\d{1,2})\.(?P<m2>\d{1,2})"
)


def parse_rules(text: Any) -> tuple[Rule, ...]:
    """Parse KIELLONVOIMASSAOLO.

    Example: "Ongintakielto (KalL 54 §), voimassa: 1.1-30.4<br>Pilkintäkielto ...".
    """
    if not text:
        return ()
    rules: dict[Rule, None] = {}
    for part in re.split(r"<br\s*/?>", str(text), flags=re.IGNORECASE):
        m = _RULE_RE.match(part)
        # A month 13 in the source would break the sensor when dates are counted.
        if m and all(1 <= int(m[k]) <= 12 for k in ("m1", "m2")) and int(m["d2"]) > 0:
            rule = Rule(
                m["name"].strip(),
                (int(m["d1"]), int(m["m1"])),
                (int(m["d2"]), int(m["m2"])),
            )
            rules[rule] = None
    return tuple(rules)


def _parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value).strip().rstrip("Z")[:10])
    except ValueError:
        return None


# --- geometry -------------------------------------------------------------------


def _ring_contains(ring: list[list[float]], x: float, y: float) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _polygons(geometry: dict[str, Any]) -> list[list[list[list[float]]]]:
    kind = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if kind == "Polygon":
        return [coords]
    if kind == "MultiPolygon":
        return list(coords)
    return []


def contains(geometry: dict[str, Any] | None, lon: float, lat: float) -> bool:
    """Point-in-polygon for GeoJSON Polygon and MultiPolygon, holes included."""
    if not geometry:
        return False
    for polygon in _polygons(geometry):
        if (
            polygon
            and _ring_contains(polygon[0], lon, lat)
            and not any(_ring_contains(hole, lon, lat) for hole in polygon[1:])
        ):
            return True
    return False


def _rings(geometry: dict[str, Any]) -> list[list[list[float]]]:
    return [ring for polygon in _polygons(geometry) for ring in polygon]


def nearest_km(geometry: dict[str, Any] | None, lon: float, lat: float) -> float:
    """Distance to the closest polygon edge (local flat-earth approximation)."""
    if not geometry:
        return math.inf
    kx = 111.32 * math.cos(math.radians(lat))
    ky = 110.57
    best = math.inf
    for ring in _rings(geometry):
        pts = [((p[0] - lon) * kx, (p[1] - lat) * ky) for p in ring]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:], strict=False):
            dx, dy = x2 - x1, y2 - y1
            length2 = dx * dx + dy * dy
            t = (
                0.0
                if length2 == 0
                else max(0.0, min(1.0, -(x1 * dx + y1 * dy) / length2))
            )
            best = min(best, math.hypot(x1 + t * dx, y1 + t * dy))
    return best


def bbox(lat: float, lon: float, km: float) -> tuple[float, float, float, float]:
    """(min_lon, min_lat, max_lon, max_lat) around a point."""
    dlat = km / 110.57
    dlon = km / (111.32 * max(math.cos(math.radians(lat)), 0.01))
    return lon - dlon, lat - dlat, lon + dlon, lat + dlat


def parse_features(
    payload: dict[str, Any], lat: float, lon: float
) -> list[Restriction]:
    """Turn a GeoJSON FeatureCollection into restrictions, closest first.

    Polygons of the same restriction (KIELLONTUNNUS) are merged.
    """
    merged: dict[str, Restriction] = {}
    for i, feature in enumerate(payload.get("features") or []):
        props = feature.get("properties") or {}
        geometry = feature.get("geometry")
        inside = contains(geometry, lon, lat)
        distance = 0.0 if inside else nearest_km(geometry, lon, lat)
        rid = str(props.get("KIELLONTUNNUS") or feature.get("id") or i)
        if (old := merged.get(rid)) is not None:
            merged[rid] = replace(
                old,
                inside=old.inside or inside,
                distance_km=min(old.distance_km, distance),
            )
            continue
        merged[rid] = Restriction(
            id=rid,
            title=str(props.get("KIELLONNIMI") or "Kalastusrajoitus"),
            rules=parse_rules(props.get("KIELLONVOIMASSAOLO")),
            text=props.get("KIELLONLISATIETO") or None,
            valid_from=_parse_date(props.get("KIELLONVOIMAANTULOPVM")),
            valid_to=_parse_date(props.get("KIELLONPAATTYMISPVM")),
            updated=_parse_date(props.get("VIIMEISINPAIVITYS")),
            inside=inside,
            distance_km=distance,
        )
    return sorted(merged.values(), key=lambda r: (not r.inside, r.distance_km))


class RestrictionClient:
    """Query the WFS around a point."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Initialise with Home Assistant's shared session."""
        self._session = session

    async def async_get(
        self, lat: float, lon: float, km: float = NEARBY_KM
    ) -> list[Restriction]:
        """Restriction areas within `km` of the point."""
        min_lon, min_lat, max_lon, max_lat = bbox(lat, lon, km)
        params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": LAYER,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            # "EPSG:4326" (not the URN) keeps GeoServer in lon/lat order.
            "bbox": f"{min_lon:.6f},{min_lat:.6f},{max_lon:.6f},{max_lat:.6f},EPSG:4326",
            "count": str(MAX_FEATURES),
        }
        try:
            async with self._session.get(
                WFS_URL, params=params, timeout=REQUEST_TIMEOUT
            ) as resp:
                resp.raise_for_status()
                payload = await asyncio.to_thread(json.loads, await resp.read())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SuomenkalatError(
                f"Kalastusrajoitus WFS failed: {error_text(err)}"
            ) from None
        if not isinstance(payload, dict):
            raise SuomenkalatError("Kalastusrajoitus WFS returned no GeoJSON")
        try:
            return await asyncio.to_thread(parse_features, payload, lat, lon)
        except (AttributeError, LookupError, TypeError, ValueError) as err:
            raise SuomenkalatError(
                f"Kalastusrajoitus WFS returned bad data: {error_text(err)}"
            ) from None
