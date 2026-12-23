"""Restriction area binary sensor for one fishing location."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, RESTRICTIONS_URL
from .coordinator import RestrictionCoordinator

# The coordinator fetches the data for all entities.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the restriction sensor for a location."""
    async_add_entities([RestrictionSensor(entry.runtime_data.restrictions, entry)])


class RestrictionSensor(CoordinatorEntity[RestrictionCoordinator], BinarySensorEntity):
    """On when the location lies inside an active restriction area."""

    _attr_has_entity_name = True
    _attr_translation_key = "restriction_area"
    _attr_attribution = "Kalastusrajoitus.fi, Maa- ja metsätalousministeriö (CC BY 4.0)"

    _unrecorded_attributes = frozenset({"restrictions", "nearby"})

    def __init__(self, coordinator: RestrictionCoordinator, entry: ConfigEntry) -> None:
        """Initialise for one location."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_restriction_area"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    async def async_added_to_hass(self) -> None:
        """Seasons change at midnight, between two fetches."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_change(
                self.hass, self._on_midnight, hour=0, minute=0, second=5
            )
        )

    @callback
    def _on_midnight(self, _now: Any) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """An earlier answer is shown during an outage, see `check_failed`."""
        return self.coordinator.usable

    def _active(self) -> list:
        today = dt_util.now().date()
        return [r for r in self.coordinator.data or [] if r.active(today)]

    @property
    def is_on(self) -> bool | None:
        """Inside at least one active restriction area."""
        if self.coordinator.data is None:
            return None
        return any(r.inside for r in self._active())

    @property
    def icon(self) -> str:
        """Icon follows the state."""
        return "mdi:fish-off" if self.is_on else "mdi:map-marker-check"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Areas covering the location and those within 2 km."""
        active = self._active()
        today = dt_util.now().date()
        return {
            "restrictions": [r.as_dict(today) for r in active if r.inside],
            "nearby": [r.as_dict(today) for r in active if not r.inside][:20],
            "nearby_count": sum(1 for r in active if not r.inside),
            "check_failed": not self.coordinator.last_update_success,
            "last_checked": self.coordinator.checked.isoformat()
            if self.coordinator.checked
            else None,
            "check_also": RESTRICTIONS_URL,
        }
