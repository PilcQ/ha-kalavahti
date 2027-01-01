"""Weather, water temperature and bite index for one location."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta, tzinfo
import logging
from typing import Any

from astral import Observer
from astral.sun import elevation, noon, sunrise, sunset
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    HourlyWeather,
    IceReading,
    OpenMeteoClient,
    Station,
    SuomenkalatError,
    SykeClient,
    haversine_km,
)
from .biteindex import (
    SPECIES,
    BiteIndex,
    Conditions,
    best_window,
    compute,
    light_part,
)
from .const import CONF_LAKE_NAME, CONF_WATER_TYPE, DOMAIN, WATER_LAKE
from .data import get_data
from .restrictions import Restriction, RestrictionClient
from .solunar import Period, moon_phase, phase_name, solunar_periods
from .water import VeslaClient, WaterQuality

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = timedelta(minutes=30)
FORECAST_HOURS = 48
STATION_MAX_KM = 40
ICE_STATION_MAX_KM = 60
WATER_MAX_AGE = timedelta(days=3)


@dataclass(frozen=True, slots=True)
class SpeciesBite:
    """Bite index of one species."""

    now: BiteIndex
    best_today: tuple[datetime, int] | None


@dataclass(slots=True)
class BiteData:
    """Everything the bite sensors show."""

    now: BiteIndex
    hourly: list[BiteIndex]
    best_today: tuple[datetime, int] | None
    periods: list[Period]
    moon_phase: str
    moon_age: float
    pressure: float | None
    pressure_change_3h: float | None
    wind_speed: float | None
    wind_direction: float | None
    water_temp: float | None
    water_station: Station | None
    water_measured: str | None
    air_temp: float | None = None
    ice: IceReading | None = None
    ice_km: float | None = None
    species: dict[str, SpeciesBite] = field(default_factory=dict)
    light: str | None = None  # twilight, day or night

    @property
    def on_ice(self) -> bool:
        """Ice fishing model: a measured ice cover nearby."""
        return self.ice is not None and bool(self.ice.thickness)


def sun_times(
    lat: float, lon: float, day: date, zone: tzinfo = UTC
) -> tuple[datetime | None, datetime | None]:
    """Sunrise and sunset; None in the polar night or midnight sun.

    Not astral's sun(): it also needs the civil twilight to end, which does
    not happen in most of Finland around midsummer.
    """
    place = Observer(lat, lon)
    try:
        return sunrise(place, day, tzinfo=zone), sunset(place, day, tzinfo=zone)
    except ValueError:
        return None, None


def sun_up_at_noon(lat: float, lon: float, day: date) -> bool:
    """Tell the midnight sun from the polar night."""
    place = Observer(lat, lon)
    return elevation(place, noon(place, day, tzinfo=UTC)) > 0


def build_bite_data(
    weather: HourlyWeather,
    now: datetime,
    latitude: float,
    longitude: float,
    water: tuple[Station, str, float] | None,
    ice: tuple[IceReading, float] | None = None,
) -> BiteData:
    """Pure calculation, easy to test."""
    hour0 = now.replace(minute=0, second=0, microsecond=0)
    periods = solunar_periods(
        hour0 - timedelta(hours=3), FORECAST_HOURS + 6, latitude, longitude
    )
    index_by_ts = {ts: i for i, ts in enumerate(weather.times)}
    sun_cache: dict[date, tuple[datetime | None, datetime | None]] = {}

    water_temp = water[2] if water else None
    on_ice = ice is not None and bool(ice[0].thickness)

    def conditions(when: datetime) -> Conditions:
        i = index_by_ts.get(int(when.timestamp()))
        pressure = change = wind = air = None
        if i is not None:
            pressure = weather.pressure[i]
            wind = weather.wind_speed[i]
            air = weather.temperature[i]
            if i >= 3 and pressure is not None and weather.pressure[i - 3] is not None:
                change = pressure - weather.pressure[i - 3]
        day = when.date()
        if day not in sun_cache:
            sun_cache[day] = sun_times(latitude, longitude, day)
        rise, down = sun_cache[day]
        return Conditions(
            when=when,
            pressure=pressure,
            pressure_change_3h=change,
            wind_speed=wind,
            water_temp=water_temp,
            air_temp=air,
            ice=on_ice,
            sunrise=rise,
            sunset=down,
            periods=periods,
        )

    # "Now" uses the current hour's weather but the exact time for solunar/light.
    current = conditions(hour0)
    current.when = now
    now_index = compute(current)
    hours = [conditions(hour0 + timedelta(hours=h)) for h in range(FORECAST_HOURS)]
    hourly = [compute(c) for c in hours]
    local_today = dt_util.as_local(now).date()

    def best(series: list[BiteIndex]) -> tuple[datetime, int] | None:
        return best_window(
            series, 2, within=lambda b: dt_util.as_local(b.when).date() == local_today
        ) or best_window(series[:24], 2)

    species = {
        name: SpeciesBite(
            compute(current, profile), best([compute(c, profile) for c in hours[:25]])
        )
        for name, profile in SPECIES.items()
    }

    age = moon_phase(now)
    return BiteData(
        now=now_index,
        hourly=hourly,
        best_today=best(hourly),
        periods=[p for p in periods if p.end >= now],
        moon_phase=phase_name(age),
        moon_age=round(age * 29.53, 1),
        pressure=current.pressure,
        pressure_change_3h=(
            round(current.pressure_change_3h, 1)
            if current.pressure_change_3h is not None
            else None
        ),
        wind_speed=current.wind_speed,
        wind_direction=(
            weather.wind_direction[index_by_ts[int(hour0.timestamp())]]
            if int(hour0.timestamp()) in index_by_ts
            else None
        ),
        water_temp=water_temp,
        water_station=water[0] if water else None,
        water_measured=water[1] if water else None,
        air_temp=current.air_temp,
        ice=ice[0] if ice else None,
        ice_km=round(ice[1], 1) if ice else None,
        species=species,
        light=light_part(now, current.sunrise, current.sunset),
    )


class BiteCoordinator(DataUpdateCoordinator[BiteData]):
    """Fetch weather and water data every 30 minutes."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise for one location."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=UPDATE_INTERVAL,
        )
        session = async_get_clientsession(hass)
        self.weather_client = OpenMeteoClient(session)
        self.syke_client = SykeClient(session)
        self.latitude: float = entry.data[CONF_LATITUDE]
        self.longitude: float = entry.data[CONF_LONGITUDE]
        self._station: Station | None = None
        self._station_resolved = False
        self._latest: tuple[str, float] | None = None

    async def _async_station(self) -> Station | None:
        if self._station_resolved:
            return self._station
        stations = await get_data(self.hass).async_get_stations()
        if stations:
            nearest = min(
                stations,
                key=lambda s: haversine_km(
                    self.latitude, self.longitude, s.latitude, s.longitude
                ),
            )
            km = haversine_km(
                self.latitude, self.longitude, nearest.latitude, nearest.longitude
            )
            self._station = nearest if km <= STATION_MAX_KM else None
            self._station_resolved = True
        return self._station

    async def _async_water(self) -> tuple[Station, str, float] | None:
        station = await self._async_station()
        if station is None:
            return None
        try:
            self._latest = await self.syke_client.async_get_latest(station.id)
        except SuomenkalatError as err:
            # The previous reading is still good: its age is checked below.
            _LOGGER.debug("Water temperature unavailable: %s", err)
        if self._latest is None:
            return None
        measured, temp = self._latest
        when = dt_util.parse_datetime(measured)
        if when is not None:
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            if dt_util.utcnow() - when > WATER_MAX_AGE:
                return None  # e.g. no measurements under ice
        return station, measured, temp

    async def _async_ice(self) -> tuple[IceReading, float] | None:
        """Nearest recent reading. The stations are on lakes, so lakes only."""
        if self.config_entry.options.get(CONF_WATER_TYPE, WATER_LAKE) != WATER_LAKE:
            return None
        nearest = min(
            (
                (
                    reading,
                    haversine_km(
                        self.latitude,
                        self.longitude,
                        reading.station.latitude,
                        reading.station.longitude,
                    ),
                )
                for reading in await get_data(self.hass).async_get_ice()
            ),
            key=lambda item: item[1],
            default=None,
        )
        return nearest if nearest and nearest[1] <= ICE_STATION_MAX_KM else None

    async def _async_update_data(self) -> BiteData:
        try:
            weather = await self.weather_client.async_get_hourly(
                self.latitude, self.longitude
            )
        except SuomenkalatError as err:
            raise UpdateFailed(str(err)) from err
        water, ice = await asyncio.gather(self._async_water(), self._async_ice())
        return build_bite_data(
            weather, dt_util.utcnow(), self.latitude, self.longitude, water, ice
        )


# --- Restriction areas ----------------------------------------------------------

RESTRICTIONS_INTERVAL = timedelta(hours=12)
RESTRICTIONS_RETRY = timedelta(minutes=30)
# An earlier answer is shown, marked as unchecked, for this long.
RESTRICTIONS_MAX_AGE = timedelta(days=14)
RESTRICTIONS_STORAGE_VERSION = 1


def restriction_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """The saved restriction areas of one location."""
    return Store(
        hass, RESTRICTIONS_STORAGE_VERSION, f"{DOMAIN}.restrictions.{entry_id}"
    )


class RestrictionCoordinator(DataUpdateCoordinator[list[Restriction]]):
    """Restriction areas around a location, refreshed twice a day.

    The last answer is kept in .storage, so an outage of the ministry's
    service does not hide a known restriction, not even after a restart.
    """

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise for one location."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} restrictions {entry.title}",
            update_interval=RESTRICTIONS_INTERVAL,
        )
        self.client = RestrictionClient(async_get_clientsession(hass))
        self.latitude: float = entry.data[CONF_LATITUDE]
        self.longitude: float = entry.data[CONF_LONGITUDE]
        self.checked: datetime | None = None
        self._store = restriction_store(hass, entry.entry_id)

    @property
    def usable(self) -> bool:
        """There is an answer and it is not too old."""
        return (
            self.checked is not None
            and dt_util.utcnow() - self.checked <= RESTRICTIONS_MAX_AGE
        )

    async def async_load_saved(self) -> None:
        """Start from the saved answer if it is for the same coordinates."""
        saved = await self._store.async_load()
        if not saved or saved.get("place") != [self.latitude, self.longitude]:
            return
        try:
            items = [Restriction.from_storage(row) for row in saved["items"]]
            checked = dt_util.parse_datetime(saved["checked"])
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.debug("Saved restrictions ignored: %s", err)
            return
        self.data, self.checked = items, checked

    async def _async_update_data(self) -> list[Restriction]:
        try:
            items = await self.client.async_get(self.latitude, self.longitude)
        except SuomenkalatError as err:
            self.update_interval = RESTRICTIONS_RETRY
            raise UpdateFailed(str(err)) from err
        self.update_interval = RESTRICTIONS_INTERVAL
        self.checked = dt_util.utcnow()
        await self._store.async_save(
            {
                "place": [self.latitude, self.longitude],
                "checked": self.checked.isoformat(),
                "items": [item.to_storage() for item in items],
            }
        )
        return items


# --- Water quality --------------------------------------------------------------

# Lakes are sampled a few times a year at most.
WATER_QUALITY_REFRESH = timedelta(days=30)
WATER_QUALITY_CHECK = timedelta(hours=12)
WATER_QUALITY_VERSION = 1
# How far a sampling site can be when the lake's size is not known.
LAKE_KM = 5.0
PLACE_KM = 3.0


def water_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """The saved water quality of one location."""
    return Store(hass, WATER_QUALITY_VERSION, f"{DOMAIN}.water.{entry_id}")


class WaterCoordinator(DataUpdateCoordinator[WaterQuality]):
    """Humus and clarity of the location's lake, read once a month."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise for one location."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} water quality {entry.title}",
            update_interval=WATER_QUALITY_CHECK,
        )
        self.client = VeslaClient(async_get_clientsession(hass))
        self.latitude: float = entry.data[CONF_LATITUDE]
        self.longitude: float = entry.data[CONF_LONGITUDE]
        self.data = WaterQuality()
        self.fetched: datetime | None = None
        self._store = water_store(hass, entry.entry_id)

    @property
    def is_lake(self) -> bool:
        """Only lakes are looked up."""
        return self.config_entry.options.get(CONF_WATER_TYPE, WATER_LAKE) == WATER_LAKE

    def _place(self) -> list[Any]:
        name = self.config_entry.data.get(CONF_LAKE_NAME)
        return [self.latitude, self.longitude, name]

    async def async_load_saved(self) -> None:
        """Start from the saved answer if it is for the same place."""
        saved = await self._store.async_load()
        if not self.is_lake or not saved or saved.get("place") != self._place():
            return
        try:
            quality = WaterQuality(**saved["quality"])
            fetched = dt_util.parse_datetime(saved["fetched"])
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.debug("Saved water quality ignored: %s", type(err).__name__)
            return
        self.data, self.fetched = quality, fetched

    async def _async_update_data(self) -> WaterQuality:
        now = dt_util.utcnow()
        if not self.is_lake or (
            self.fetched and now - self.fetched < WATER_QUALITY_REFRESH
        ):
            return self.data
        name = self.config_entry.data.get(CONF_LAKE_NAME)
        max_km, max_depth = (LAKE_KM if name else PLACE_KM), None
        try:
            if name:
                lakes = await get_data(self.hass).async_get_lakes()
                key = self.config_entry.unique_id
                lake = next((lake for lake in lakes if lake.key == key), None)
                if lake:
                    # Big lakes are long: the samples can be far from the centre.
                    max_km = 3 * lake.radius_km + 2
                    max_depth = lake.depth_max
            quality = await self.client.async_get(
                name, self.latitude, self.longitude, max_km, now.year
            )
        except SuomenkalatError as err:
            raise UpdateFailed(str(err)) from None
        quality = replace(quality, max_depth=max_depth)
        self.fetched = now
        await self._store.async_save(
            {
                "place": self._place(),
                "fetched": now.isoformat(),
                "quality": quality.to_storage(),
            }
        )
        return quality
