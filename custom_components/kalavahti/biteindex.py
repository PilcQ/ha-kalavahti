"""Bite index: how good the fishing weather is, 0–100.

A transparent, rule-of-thumb model. Each factor gives a 0–100 score and the
index is their weighted mean. Missing factors (e.g. water temperature under
ice) are left out and the remaining weights are rescaled.

Factor               Weight  Best when
pressure trend        35     falling slowly (−0.5…−3 hPa / 3 h)
solunar               25     inside a major period, near new or full moon
wind                  15     light breeze 1–6 m/s
light                 15     around sunrise and sunset
water temperature     10     10–18 °C

On ice (a measured ice cover near the location) the weights are different:

pressure trend        40     falling slowly
solunar               20     inside a major period, near new or full moon
light                 20     sunrise and sunset, daytime almost as good
air temperature       10     −8…+2 °C
wind                  10     at most 5 m/s
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import math

from .solunar import Period, moon_phase

WEIGHTS: dict[str, float] = {
    "pressure": 35,
    "solunar": 25,
    "wind": 15,
    "light": 15,
    "water": 10,
}

ICE_WEIGHTS: dict[str, float] = {
    "pressure": 40,
    "solunar": 20,
    "light": 20,
    "air": 10,
    "wind": 10,
}

# Upper limits in °C (exclusive) and the score below each.
WaterBands = tuple[tuple[float, float], ...]


@dataclass(frozen=True, slots=True)
class Profile:
    """What a kind of fish prefers. Rules of thumb, not measured catch rates."""

    weights: dict[str, float]
    ice_weights: dict[str, float]
    light: dict[str, float]
    ice_light: dict[str, float]
    water: WaterBands


def _open(
    pressure: float, solunar: float, wind: float, light: float, water: float
) -> dict[str, float]:
    return {
        "pressure": pressure,
        "solunar": solunar,
        "wind": wind,
        "light": light,
        "water": water,
    }


def _ice(
    pressure: float, solunar: float, light: float, air: float, wind: float
) -> dict[str, float]:
    return {
        "pressure": pressure,
        "solunar": solunar,
        "light": light,
        "air": air,
        "wind": wind,
    }


def _light(twilight: float, day: float, night: float) -> dict[str, float]:
    return {"twilight": twilight, "day": day, "night": night}


# Any fish: dawn and dusk are best, daytime fair, night poor. Under ice the
# short day is mostly good.
GENERAL = Profile(
    weights=WEIGHTS,
    ice_weights=ICE_WEIGHTS,
    light=_light(100, 55, 30),
    ice_light=_light(100, 80, 20),
    water=((4, 45), (10, 75), (18.01, 100), (22.01, 75), (math.inf, 40)),
)

SPECIES: dict[str, Profile] = {
    # Zander hunts in dim light and wants warm water.
    "kuha": Profile(
        weights=_open(25, 15, 10, 35, 15),
        ice_weights=_ice(35, 20, 30, 5, 10),
        light=_light(100, 35, 80),
        ice_light=_light(100, 40, 60),
        water=((6, 20), (10, 45), (15, 80), (24, 100), (math.inf, 70)),
    ),
    # Pike hunts by sight and is at its best in cool water.
    "hauki": Profile(
        weights=_open(30, 15, 20, 15, 20),
        ice_weights=_ice(40, 20, 25, 5, 10),
        light=_light(100, 75, 20),
        ice_light=_light(100, 75, 10),
        water=((4, 50), (8, 85), (16, 100), (20, 70), (math.inf, 35)),
    ),
    # Perch feeds in daylight.
    "ahven": Profile(
        weights=_open(30, 15, 15, 25, 15),
        ice_weights=_ice(40, 15, 30, 5, 10),
        light=_light(90, 90, 10),
        ice_light=_light(90, 100, 5),
        water=((6, 40), (12, 70), (22, 100), (math.inf, 70)),
    ),
}

RATINGS: list[tuple[int, str]] = [
    (30, "poor"),
    (50, "fair"),
    (70, "good"),
    (101, "excellent"),
]


def pressure_score(
    change_3h: float | None, pressure: float | None = None
) -> float | None:
    """Score the 3-hour pressure change in hPa."""
    if change_3h is None:
        return None
    if change_3h <= -3:
        return 45  # falling fast: front or storm arriving
    if change_3h <= -0.5:
        return 100  # falling slowly: classic good bite
    if change_3h < 0.5:
        # stable: good, a bit less under a strong high
        return 60 if pressure is not None and pressure > 1025 else 75
    if change_3h < 2:
        return 50  # rising slowly
    return 25  # rising fast: after a front


def wind_score(speed: float | None) -> float | None:
    """Score wind speed in m/s."""
    if speed is None:
        return None
    if speed < 1:
        return 65
    if speed <= 6:
        return 100
    if speed <= 9:
        return 70
    if speed <= 12:
        return 40
    return 10


def water_score(temp: float | None, bands: WaterBands = GENERAL.water) -> float | None:
    """Score surface water temperature in °C."""
    if temp is None:
        return None
    return next(score for limit, score in bands if temp < limit)


def solunar_score(when: datetime, periods: list[Period]) -> float:
    """Score solunar timing and moon phase."""
    phase = moon_phase(when)
    # Distance from new (0/1) or full (0.5) moon, in days.
    days_off = min(phase, abs(phase - 0.5), 1 - phase) * 29.53
    phase_bonus = 20 if days_off <= 3 else 0
    if any(p.kind == "major" and p.contains(when) for p in periods):
        return min(100, 80 + phase_bonus)
    if any(p.kind == "minor" and p.contains(when) for p in periods):
        return min(100, 60 + phase_bonus)
    return 35 + phase_bonus


def light_part(
    when: datetime, sunrise: datetime | None, sunset: datetime | None
) -> str | None:
    """Twilight, day or night. None in the polar night or midnight sun."""
    if sunrise is None or sunset is None:
        return None
    window = timedelta(hours=1, minutes=30)
    if abs(when - sunrise) <= window or abs(when - sunset) <= window:
        return "twilight"
    return "day" if sunrise < when < sunset else "night"


def ice_wind_score(speed: float | None) -> float | None:
    """Wind does not reach the fish, but it does reach the angler."""
    if speed is None:
        return None
    if speed <= 5:
        return 100
    if speed <= 8:
        return 70
    if speed <= 12:
        return 40
    return 10


def ice_air_score(temp: float | None) -> float | None:
    """Score air temperature in °C for ice fishing."""
    if temp is None:
        return None
    if -8 <= temp <= 2:
        return 100
    if -15 <= temp < -8:
        return 70
    if temp > 2:
        return 60
    return 35


def rating(index: float) -> str:
    """Word for an index value."""
    return next(name for limit, name in RATINGS if index < limit)


@dataclass(slots=True)
class Conditions:
    """Inputs for one point in time."""

    when: datetime
    pressure: float | None = None
    pressure_change_3h: float | None = None
    wind_speed: float | None = None
    water_temp: float | None = None
    air_temp: float | None = None
    ice: bool = False
    sunrise: datetime | None = None
    sunset: datetime | None = None
    periods: list[Period] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class BiteIndex:
    """Result for one point in time."""

    when: datetime
    value: int
    rating: str
    scores: dict[str, int]
    # Per cent, rescaled when a factor is missing.
    weights: dict[str, int] = field(default_factory=dict)


def compute(c: Conditions, profile: Profile = GENERAL) -> BiteIndex:
    """Weighted mean of the available factor scores."""
    weights = profile.ice_weights if c.ice else profile.weights
    part = light_part(c.when, c.sunrise, c.sunset)
    light = profile.ice_light if c.ice else profile.light
    raw: dict[str, float | None] = {
        "pressure": pressure_score(c.pressure_change_3h, c.pressure),
        "solunar": solunar_score(c.when, c.periods),
        "light": light[part] if part else 50,
    }
    if c.ice:
        raw["air"] = ice_air_score(c.air_temp)
        raw["wind"] = ice_wind_score(c.wind_speed)
    else:
        raw["wind"] = wind_score(c.wind_speed)
        raw["water"] = water_score(c.water_temp, profile.water)
    scores = {k: v for k, v in raw.items() if v is not None}
    total_weight = sum(weights[k] for k in scores)
    value = round(sum(weights[k] * v for k, v in scores.items()) / total_weight)
    return BiteIndex(
        c.when,
        value,
        rating(value),
        {k: round(v) for k, v in scores.items()},
        {k: round(100 * weights[k] / total_weight) for k in scores},
    )


def best_window(
    hourly: list[BiteIndex],
    hours: int = 2,
    within: Callable[[BiteIndex], bool] | None = None,
) -> tuple[datetime, int] | None:
    """Start of the best run of `hours` consecutive hours and its mean index."""
    items = [h for h in hourly if within is None or within(h)]
    best: tuple[datetime, int] | None = None
    for i in range(len(items) - hours + 1):
        chunk = items[i : i + hours]
        mean = round(sum(h.value for h in chunk) / hours)
        if best is None or mean > best[1]:
            best = (chunk[0].when, mean)
    return best
