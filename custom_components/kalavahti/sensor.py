"""Rule sensors for one fishing location."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_NAME, EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    ATTRIBUTION,
    CONF_LAKE_NAME,
    CONF_VUOKSI,
    CONF_WATER_TYPE,
    DOMAIN,
    NAME,
    RESTRICTIONS_URL,
    WATER_LAKE,
)
from .data import SIGNAL_RULES_UPDATED, KalavahtiData, get_data
from .rules import RULES_VERIFIED, Evaluation, Place, evaluate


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
        state_class=None,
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
    async_add_entities(KalavahtiRuleSensor(entry, desc) for desc in SENSORS)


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
