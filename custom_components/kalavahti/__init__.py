"""Kalavahti: Finnish fishing rules, bite index and restriction areas."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, RULES_REFRESH
from .coordinator import (
    BiteCoordinator,
    RestrictionCoordinator,
    WaterCoordinator,
    restriction_store,
    water_store,
)
from .data import get_data, shared_store
from .frontend import async_register_card

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]


@dataclass(slots=True)
class KalavahtiRuntime:
    """Per-location coordinators."""

    bite: BiteCoordinator
    restrictions: RestrictionCoordinator
    water: WaterCoordinator


type KalavahtiConfigEntry = ConfigEntry[KalavahtiRuntime]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the bundled dashboard card."""
    get_data(hass)
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> bool:
    """Set up one fishing location."""
    data = get_data(hass)
    if data.unsub_rules_timer is None:
        # First location: fetch rule texts now and twice a day after that.
        data.unsub_rules_timer = async_track_time_interval(
            hass, data.async_refresh_rules, RULES_REFRESH
        )
        entry.async_create_background_task(
            hass, data.async_refresh_rules(), f"{DOMAIN}_rules_refresh"
        )

    bite = BiteCoordinator(hass, entry)
    restrictions = RestrictionCoordinator(hass, entry)
    await restrictions.async_load_saved()
    water = WaterCoordinator(hass, entry)
    await water.async_load_saved()
    entry.runtime_data = KalavahtiRuntime(bite, restrictions, water)

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Never wait for the network here: a service that does not answer would
    # hold up the start of Home Assistant. The rules work offline and the saved
    # restrictions are already shown; the rest appears when the answers come.
    for name, coordinator in (
        ("bite", bite),
        ("restrictions", restrictions),
        ("water_quality", water),
    ):
        entry.async_create_background_task(
            hass, coordinator.async_refresh(), f"{DOMAIN}_{name}"
        )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> bool:
    """Unload a location."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    others = [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.entry_id != entry.entry_id and e.state is ConfigEntryState.LOADED
    ]
    data = get_data(hass)
    if unloaded and not others and data.unsub_rules_timer:
        data.unsub_rules_timer()
        data.unsub_rules_timer = None
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> None:
    """Delete the location's saved restriction areas and water quality."""
    await restriction_store(hass, entry.entry_id).async_remove()
    await water_store(hass, entry.entry_id).async_remove()
    # The lake list is shared by all locations: it goes with the last one.
    if not any(
        other.entry_id != entry.entry_id
        for other in hass.config_entries.async_entries(DOMAIN)
    ):
        get_data(hass).async_shutdown()
        await shared_store(hass).async_remove()
        hass.data.pop(DOMAIN, None)


async def _async_reload(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
