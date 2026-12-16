"""Solunar periods computed locally, without any external service.

Moon position uses the low-precision series also used by SunCalc
(after Astronomical Algorithms, Meeus), accurate to about a degree,
which is plenty for periods that last one to two hours.

Major periods: moon overhead (upper transit) and underfoot (lower transit),
±1 h. Minor periods: moonrise and moonset, ±30 min.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import math

RAD = math.pi / 180
J2000 = 2451545.0
OBLIQUITY = 23.4397 * RAD
MOON_HORIZON = 0.133 * RAD  # mean parallax minus refraction and semi-diameter
STEP = timedelta(minutes=5)

MAJOR_HALF = timedelta(hours=1)
MINOR_HALF = timedelta(minutes=30)
SYNODIC_MONTH = 29.530588853


def _julian(when: datetime) -> float:
    return when.timestamp() / 86400.0 + 2440587.5


def moon_altitude(when: datetime, latitude: float, longitude: float) -> float:
    """Moon altitude above the horizon in radians."""
    d = _julian(when) - J2000
    mean_lon = RAD * (218.316 + 13.176396 * d)
    anomaly = RAD * (134.963 + 13.064993 * d)
    arg_lat = RAD * (93.272 + 13.229350 * d)
    ecl_lon = mean_lon + RAD * 6.289 * math.sin(anomaly)
    ecl_lat = RAD * 5.128 * math.sin(arg_lat)

    ra = math.atan2(
        math.sin(ecl_lon) * math.cos(OBLIQUITY)
        - math.tan(ecl_lat) * math.sin(OBLIQUITY),
        math.cos(ecl_lon),
    )
    dec = math.asin(
        math.sin(ecl_lat) * math.cos(OBLIQUITY)
        + math.cos(ecl_lat) * math.sin(OBLIQUITY) * math.sin(ecl_lon)
    )
    sidereal = RAD * (280.16 + 360.9856235 * d) + RAD * longitude
    hour_angle = sidereal - ra
    phi = RAD * latitude
    return math.asin(
        math.sin(phi) * math.sin(dec)
        + math.cos(phi) * math.cos(dec) * math.cos(hour_angle)
    )


def moon_phase(when: datetime) -> float:
    """Moon age as a fraction of the synodic month: 0 new, 0.5 full."""
    # Reference new moon 2000-01-06 18:14 UTC.
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=UTC)
    days = (when - ref).total_seconds() / 86400.0
    return (days / SYNODIC_MONTH) % 1.0


def phase_name(phase: float) -> str:
    """Name of the phase, matching Home Assistant's moon sensor states."""
    names = [
        "new_moon",
        "waxing_crescent",
        "first_quarter",
        "waxing_gibbous",
        "full_moon",
        "waning_gibbous",
        "last_quarter",
        "waning_crescent",
    ]
    return names[int((phase * 8) + 0.5) % 8]


@dataclass(frozen=True, slots=True)
class Period:
    """One solunar period."""

    kind: str  # "major" or "minor"
    event: str  # "overhead", "underfoot", "moonrise", "moonset"
    peak: datetime

    @property
    def start(self) -> datetime:
        """When the period starts."""
        return self.peak - (MAJOR_HALF if self.kind == "major" else MINOR_HALF)

    @property
    def end(self) -> datetime:
        """When the period ends."""
        return self.peak + (MAJOR_HALF if self.kind == "major" else MINOR_HALF)

    def contains(self, when: datetime) -> bool:
        """Is `when` inside the period."""
        return self.start <= when <= self.end


def solunar_periods(
    start: datetime, hours: int, latitude: float, longitude: float
) -> list[Period]:
    """All periods whose peak falls in [start, start + hours)."""
    end = start + timedelta(hours=hours)
    periods: list[Period] = []
    t = start
    prev = moon_altitude(t, latitude, longitude)
    prev_slope: float | None = None
    while t < end:
        nxt_t = t + STEP
        nxt = moon_altitude(nxt_t, latitude, longitude)
        slope = nxt - prev
        if prev < MOON_HORIZON <= nxt:
            periods.append(Period("minor", "moonrise", _interp(t, prev, nxt)))
        elif prev >= MOON_HORIZON > nxt:
            periods.append(Period("minor", "moonset", _interp(t, prev, nxt)))
        if prev_slope is not None:
            if prev_slope > 0 >= slope:
                periods.append(Period("major", "overhead", t))
            elif prev_slope < 0 <= slope:
                periods.append(Period("major", "underfoot", t))
        prev, prev_slope, t = nxt, slope, nxt_t
    return periods


def _interp(t: datetime, a: float, b: float) -> datetime:
    frac = (MOON_HORIZON - a) / (b - a) if b != a else 0.5
    return t + STEP * frac
