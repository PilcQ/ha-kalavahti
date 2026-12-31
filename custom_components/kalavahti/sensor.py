"""Rule sensors for one fishing location."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_NAME,
    PERCENTAGE,
    EntityCategory,
    UnitOfLength,
    UnitOfPressure,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .biteindex import RATINGS, SPECIES
from .const import (
    ATTRIBUTION,
    CONF_LAKE_NAME,
    CONF_VUOKSI,
    CONF_WATER_COLOUR,
    CONF_WATER_TYPE,
    DOMAIN,
    NAME,
    RESTRICTIONS_URL,
    WATER_COLOUR_AUTO,
    WATER_LAKE,
)
from .coordinator import (
    BiteCoordinator,
    BiteData,
    WaterCoordinator,
    sun_times,
    sun_up_at_noon,
)
from .data import SIGNAL_RULES_UPDATED, KalavahtiData, get_data
from .lures import ICE, OPEN_WATER, Conditions, methods, reasons, summary
from .rules import RULES_VERIFIED, Evaluation, Place, evaluate

# The coordinators fetch the data for all entities.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class KalavahtiSensorDescription(SensorEntityDescription):
    """Describes a Kalavahti sensor."""

    value_fn: Callable[[Evaluation], Any]
    attrs_fn: Callable[[Evaluation, KalavahtiData], dict[str, Any]]


def _protected_attrs(ev: Evaluation, data: KalavahtiData) -> dict[str, Any]:
    return {
        "species": [
            {
                "slug": p.slug,
                "name": p.name,
                "reason": p.reason,
                "only": p.partial,
                "until": p.until.isoformat() if p.until else None,
                "rule_text": data.rules_texts.get(p.slug, {}).get("rauhoitusaika"),
                "url": data.rules_texts.get(p.slug, {}).get("url"),
            }
            for p in ev.protected
        ],
        "names": ", ".join(
            f"{p.name} ({p.partial})" if p.partial else p.name for p in ev.protected
        ),
        "notes": ev.notes,
        "rules_verified": RULES_VERIFIED,
        "source_checked": data.rules_checked,
        "regional_rules": RESTRICTIONS_URL,
    }


def _size_attrs(ev: Evaluation, data: KalavahtiData) -> dict[str, Any]:
    return {
        "sizes": [
            {
                "slug": s.slug,
                "name": s.name,
                "cm": s.cm,
                "note": s.note,
                "rule_text": data.rules_texts.get(s.slug, {}).get("pyyntimitta"),
            }
            for s in ev.sizes
        ],
        "summary": ", ".join(f"{s.name} {s.cm} cm" for s in ev.sizes),
        "regional_rules": RESTRICTIONS_URL,
    }


SENSORS: tuple[KalavahtiSensorDescription, ...] = (
    KalavahtiSensorDescription(
        key="protected_species",
        translation_key="protected_species",
        icon="mdi:fish-off",
        value_fn=lambda ev: len(ev.protected),
        attrs_fn=_protected_attrs,
    ),
    KalavahtiSensorDescription(
        key="size_limits",
        translation_key="size_limits",
        icon="mdi:ruler",
        value_fn=lambda ev: len(ev.sizes),
        attrs_fn=_size_attrs,
    ),
    KalavahtiSensorDescription(
        key="next_rule_change",
        translation_key="next_rule_change",
        icon="mdi:calendar-arrow-right",
        device_class=SensorDeviceClass.DATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda ev: ev.next_change,
        attrs_fn=lambda ev, data: {},
    ),
)


def place_from_entry(entry: ConfigEntry) -> Place:
    """Build the rule inputs from a config entry."""
    return Place(
        latitude=entry.data[CONF_LATITUDE],
        water_type=entry.options.get(CONF_WATER_TYPE, WATER_LAKE),
        vuoksi=entry.options.get(CONF_VUOKSI, False),
        lake_name=entry.data.get(CONF_LAKE_NAME),
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the rule sensors for a location."""
    entities: list[SensorEntity] = [KalavahtiRuleSensor(entry, d) for d in SENSORS]
    entities.extend(
        KalavahtiBiteSensor(entry.runtime_data.bite, entry, d) for d in BITE_SENSORS
    )
    entities.append(KalavahtiLureSensor(entry))
    async_add_entities(entities)


class KalavahtiRuleSensor(SensorEntity):
    """A sensor computed from the national rule table."""

    entity_description: KalavahtiSensorDescription
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_attribution = ATTRIBUTION

    def __init__(
        self, entry: ConfigEntry, description: KalavahtiSensorDescription
    ) -> None:
        """Initialise for one location."""
        self.entity_description = description
        self._place = place_from_entry(entry)
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.data.get(CONF_NAME) or entry.title,
            manufacturer=NAME,
            model="Kalapaikka",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url="https://suomenkalat.fi/",
        )
        self._evaluation: Evaluation | None = None

    async def async_added_to_hass(self) -> None:
        """Recalculate now, after midnight and when rule texts refresh."""
        self._recalculate()
        self.async_on_remove(
            async_track_time_change(
                self.hass, self._on_midnight, hour=0, minute=0, second=5
            )
        )
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_RULES_UPDATED, self._on_rules)
        )

    @callback
    def _on_midnight(self, _now: Any) -> None:
        self._recalculate()
        self.async_write_ha_state()

    @callback
    def _on_rules(self) -> None:
        self.async_write_ha_state()

    @callback
    def _recalculate(self) -> None:
        today: date = dt_util.now().date()
        self._evaluation = evaluate(self._place, today)

    @property
    def native_value(self) -> Any:
        """Current value."""
        if self._evaluation is None:
            return None
        return self.entity_description.value_fn(self._evaluation)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Details for the card and automations."""
        if self._evaluation is None:
            return {}
        return self.entity_description.attrs_fn(self._evaluation, get_data(self.hass))


# --- Bite index sensors -----------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class BiteSensorDescription(SensorEntityDescription):
    """Describes a sensor fed by the bite coordinator."""

    value_fn: Callable[[BiteData], Any]
    attrs_fn: Callable[[BiteData], dict[str, Any]] = lambda d: {}
    available_fn: Callable[[BiteData], bool] = lambda d: True


def _iso(when: datetime | None) -> str | None:
    return when.isoformat() if when else None


def _bite_attrs(d: BiteData) -> dict[str, Any]:
    return {
        "mode": "ice" if d.on_ice else "open_water",
        "rating": d.now.rating,
        "scores": d.now.scores,
        "weights": d.now.weights,
        "best_today_start": _iso(d.best_today[0]) if d.best_today else None,
        "best_today_index": d.best_today[1] if d.best_today else None,
        "forecast": [{"time": _iso(h.when), "index": h.value} for h in d.hourly],
        "solunar": [
            {
                "kind": p.kind,
                "event": p.event,
                "peak": _iso(p.peak),
                "start": _iso(p.start),
                "end": _iso(p.end),
            }
            for p in d.periods
        ],
        "moon_phase": d.moon_phase,
        "moon_age_days": d.moon_age,
        "pressure": d.pressure,
        "pressure_change_3h": d.pressure_change_3h,
        "wind_speed": d.wind_speed,
        "wind_direction": d.wind_direction,
        "water_temperature": d.water_temp,
        "air_temperature": d.air_temp,
    }


def _species_attrs(d: BiteData, species: str) -> dict[str, Any]:
    bite = d.species[species]
    return {
        "fish": species,
        "mode": "ice" if d.on_ice else "open_water",
        "rating": bite.now.rating,
        "scores": bite.now.scores,
        "weights": bite.now.weights,
        "best_today_start": _iso(bite.best_today[0]) if bite.best_today else None,
        "best_today_index": bite.best_today[1] if bite.best_today else None,
    }


SPECIES_SENSORS = tuple(
    BiteSensorDescription(
        key=f"bite_index_{species}",
        translation_key=f"bite_index_{species}",
        icon="mdi:fish",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d, s=species: d.species[s].now.value,
        attrs_fn=lambda d, s=species: _species_attrs(d, s),
    )
    for species in SPECIES
)

BITE_SENSORS: tuple[BiteSensorDescription, ...] = (
    *SPECIES_SENSORS,
    BiteSensorDescription(
        key="bite_index",
        translation_key="bite_index",
        icon="mdi:fish",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.now.value,
        attrs_fn=_bite_attrs,
    ),
    BiteSensorDescription(
        key="bite_rating",
        translation_key="bite_rating",
        icon="mdi:hook",
        device_class=SensorDeviceClass.ENUM,
        options=[name for _, name in RATINGS],
        value_fn=lambda d: d.now.rating,
    ),
    BiteSensorDescription(
        key="best_time_today",
        translation_key="best_time_today",
        icon="mdi:clock-star-four-points",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: d.best_today[0] if d.best_today else None,
        attrs_fn=lambda d: {"index": d.best_today[1] if d.best_today else None},
    ),
    BiteSensorDescription(
        key="pressure_change_3h",
        translation_key="pressure_change_3h",
        icon="mdi:gauge",
        native_unit_of_measurement=UnitOfPressure.HPA,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.pressure_change_3h,
    ),
    BiteSensorDescription(
        key="water_temperature",
        translation_key="water_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.water_temp,
        available_fn=lambda d: d.water_temp is not None,
        attrs_fn=lambda d: {
            "station": d.water_station.name if d.water_station else None,
            "measured": d.water_measured,
            "source": "SYKE (CC BY 4.0)",
        },
    ),
    BiteSensorDescription(
        # Unknown when the ice was too weak to measure, see `weak_ice`.
        key="ice_thickness",
        translation_key="ice_thickness",
        icon="mdi:snowflake-alert",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.CENTIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda d: d.ice.thickness if d.ice else None,
        available_fn=lambda d: d.ice is not None,
        attrs_fn=lambda d: (
            {
                "weak_ice": d.ice.weak,
                "clear_ice_cm": d.ice.clear_ice,
                "station": d.ice.station.name,
                "distance_km": d.ice_km,
                "measured": d.ice.measured,
                "source": "SYKE (CC BY 4.0)",
            }
            if d.ice
            else {}
        ),
    ),
)


class KalavahtiBiteSensor(CoordinatorEntity[BiteCoordinator], SensorEntity):
    """A sensor computed from weather, water and the moon."""

    entity_description: BiteSensorDescription
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"forecast", "solunar"})
    _attr_attribution = (
        "Weather: Open-Meteo (CC BY 4.0). Water temperature: SYKE (CC BY 4.0)."
    )

    def __init__(
        self,
        coordinator: BiteCoordinator,
        entry: ConfigEntry,
        description: BiteSensorDescription,
    ) -> None:
        """Initialise for one location."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    @property
    def available(self) -> bool:
        """Unavailable without data, or when the factor is missing."""
        return (
            super().available
            and self.coordinator.data is not None
            and self.entity_description.available_fn(self.coordinator.data)
        )

    @property
    def native_value(self) -> Any:
        """Current value."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Details for the card and automations."""
        return self.entity_description.attrs_fn(self.coordinator.data)


# --- Lure recommendation ------------------------------------------------------


class KalavahtiLureSensor(CoordinatorEntity[WaterCoordinator], SensorEntity):
    """What to fish with now, from the lake's water and the conditions.

    Works without the weather and without water samples: the reasons then say
    what was assumed.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "lure"
    _attr_icon = "mdi:hook"
    _unrecorded_attributes = frozenset({"methods", "reasons"})
    _attr_attribution = "Water quality: SYKE VESLA (CC BY 4.0)."

    def __init__(self, entry: ConfigEntry) -> None:
        """Initialise for one location."""
        super().__init__(entry.runtime_data.water)
        self._bite: BiteCoordinator = entry.runtime_data.bite
        self._place = place_from_entry(entry)
        self._spot = (entry.data[CONF_LATITUDE], entry.data[CONF_LONGITUDE])
        self._colour: str = entry.options.get(CONF_WATER_COLOUR, WATER_COLOUR_AUTO)
        self._attr_unique_id = f"{entry.entry_id}_lure"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._recalculate()

    async def async_added_to_hass(self) -> None:
        """Follow the weather too; it also covers the change of day."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._bite.async_add_listener(self._handle_coordinator_update)
        )

    @property
    def available(self) -> bool:
        """The rules always give an answer."""
        return True

    @callback
    def _handle_coordinator_update(self) -> None:
        self._recalculate()
        super()._handle_coordinator_update()

    def _recalculate(self) -> None:
        bite = self._bite.data if self._bite.last_update_success else None
        quality = self.coordinator.data
        chosen = self._colour != WATER_COLOUR_AUTO
        today = dt_util.now().date()
        on_ice = bite is not None and bite.on_ice
        c = Conditions(
            day=today,
            water_type=self._place.water_type,
            water_class=self._colour if chosen else quality.water_class,
            quality=quality,
            chosen=chosen,
            water_temp=bite.water_temp if bite else None,
            dim=bite is not None and bite.light in ("twilight", "night"),
            wind=bite.wind_speed if bite else None,
            on_ice=on_ice,
            vuoksi=self._place.vuoksi,
        )
        listed = methods(c, evaluate(self._place, today))
        rise, down = sun_times(*self._spot, today, dt_util.get_default_time_zone())
        bites = {name: b.now.value for name, b in bite.species.items()} if bite else {}
        self._attr_native_value = summary(listed, on_ice, bites)
        self._attr_extra_state_attributes = {
            "mode": ICE if on_ice else OPEN_WATER,
            "water_class": c.water_class,
            "water_class_chosen": chosen,
            "lake": quality.lake,
            "lake_type": quality.lake_type,
            "colour_mg_pt": quality.colour,
            "secchi_m": quality.secchi,
            "max_depth_m": quality.max_depth,
            "sunrise": _iso(rise),
            "sunset": _iso(down),
            # Whole day, when there is no sunrise or sunset.
            "sun_up_all_day": (
                None if rise and down else sun_up_at_noon(*self._spot, today)
            ),
            "methods": listed,
            "reasons": reasons(c),
        }
