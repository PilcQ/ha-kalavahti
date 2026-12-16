"""Fishing restriction areas from the Ministry of Agriculture and Forestry.

Open WFS of kalastusrajoitus.fi (CC BY 4.0), layer `avoin:kalastusrajoitus`.
The layer covers bans and restrictions under the Fishing Act and ELY Centre
decisions, nature reserve bans, migratory fish waters, and regional closed
seasons and size limits that differ from the national rules.

The attribute schema is not documented, so this module keeps every property
and picks display fields by name. Geometry checks are done locally.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import math
from typing import Any

import aiohttp

from .api import REQUEST_TIMEOUT, SuomenkalatError

WFS_URL = "https://avoinkara.mmm.fi/geoserver/wfs"
LAYER = "avoin:kalastusrajoitus"
NEARBY_KM = 2.0
MAX_FEATURES = 200

_TITLE_KEYS = ("nimi", "name", "kohde", "alue", "otsikko", "title")
_TYPE_KEYS = ("rajoitustyyppi", "tyyppi", "laji", "rajoitus", "type")
_TEXT_KEYS = ("kuvaus", "selite", "rajoitusteksti", "teksti", "maarays", "description")
_URL_KEYS = ("url", "linkki", "link", "paatos", "lisatieto")
_START_KEYS = ("voimassa_alku", "alkupvm", "alkaa", "voimassaalkaen", "start", "alku")
_END_KEYS = ("voimassa_loppu", "loppupvm", "paattyy", "voimassaasti", "end", "loppu")


@dataclass(frozen=True, slots=True)
class Restriction:
    """One restriction area near a location."""

    id: str
    title: str
    kind: str | None
    text: str | None
    url: str | None
    valid_from: date | None
    valid_to: date | None
    inside: bool
    distance_km: float
    properties: dict[str, Any]

    def active(self, day: date) -> bool:
        """In force on `day`; unknown validity counts as in force."""
        if self.valid_from and day < self.valid_from:
            return False
        return not (self.valid_to and day > self.valid_to)

    def as_dict(self) -> dict[str, Any]:
        """Compact form for state attributes."""
        return {
            "title": self.title,
            "type": self.kind,
            "text": self.text,
            "url": self.url,
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "valid_to": self.valid_to.isoformat() if self.valid_to else None,
            "inside": self.inside,
            "distance_km": round(self.distance_km, 2),
        }


# --- property helpers ---------------------------------------------------------


def _pick(props: dict[str, Any], keys: tuple[str, ...]) -> Any:
    lowered = {k.casefold(): v for k, v in props.items()}
    for key in keys:
        value = lowered.get(key)
        if value not in (None, ""):
            return value
    for key in keys:  # looser: key contained in the property name
        for name, value in lowered.items():
            if key in name and value not in (None, ""):
                return value
    return None


def _parse_date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    try:
        return datetime.strptime(text.split()[0], "%d.%m.%Y").date()
    except (ValueError, IndexError):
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


def _points(geometry: dict[str, Any]) -> list[list[float]]:
    out: list[list[float]] = []

    def walk(node: Any) -> None:
        if isinstance(node, list) and node and isinstance(node[0], (int, float)):
            out.append(node)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(geometry.get("coordinates"))
    return out


def nearest_km(geometry: dict[str, Any] | None, lon: float, lat: float) -> float:
    """Distance to the closest vertex, a good-enough estimate for a few km."""
    if not geometry:
        return math.inf
    best = math.inf
    k = math.cos(math.radians(lat))
    for p in _points(geometry):
        dx = (p[0] - lon) * 111.32 * k
        dy = (p[1] - lat) * 110.57
        best = min(best, math.hypot(dx, dy))
    return best


def bbox(lat: float, lon: float, km: float) -> tuple[float, float, float, float]:
    """(min_lon, min_lat, max_lon, max_lat) around a point."""
    dlat = km / 110.57
    dlon = km / (111.32 * max(math.cos(math.radians(lat)), 0.01))
    return lon - dlon, lat - dlat, lon + dlon, lat + dlat


def parse_features(
    payload: dict[str, Any], lat: float, lon: float
) -> list[Restriction]:
    """Turn a GeoJSON FeatureCollection into restrictions, closest first."""
    result: list[Restriction] = []
    for i, feature in enumerate(payload.get("features") or []):
        props = feature.get("properties") or {}
        geometry = feature.get("geometry")
        inside = contains(geometry, lon, lat)
        title = _pick(props, _TITLE_KEYS)
        kind = _pick(props, _TYPE_KEYS)
        result.append(
            Restriction(
                id=str(feature.get("id") or i),
                title=str(title or kind or "Kalastusrajoitus"),
                kind=str(kind) if kind not in (None, "") else None,
                text=(str(t) if (t := _pick(props, _TEXT_KEYS)) else None),
                url=(str(u) if (u := _pick(props, _URL_KEYS)) else None),
                valid_from=_parse_date(_pick(props, _START_KEYS)),
                valid_to=_parse_date(_pick(props, _END_KEYS)),
                inside=inside,
                distance_km=0.0 if inside else nearest_km(geometry, lon, lat),
                properties={
                    k: v for k, v in props.items() if not isinstance(v, (dict, list))
                },
            )
        )
    result.sort(key=lambda r: (not r.inside, r.distance_km))
    return result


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
                payload = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise SuomenkalatError(f"Kalastusrajoitus WFS failed: {err}") from err
        if not isinstance(payload, dict):
            raise SuomenkalatError("Kalastusrajoitus WFS returned no GeoJSON")
        return parse_features(payload, lat, lon)
