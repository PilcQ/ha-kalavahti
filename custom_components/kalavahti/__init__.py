"""Kalavahti: Finnish fishing rules, bite index and restriction areas."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, RULES_REFRESH
from .data import get_data
from .frontend import async_register_card

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [Platform.SENSOR]

type KalavahtiConfigEntry = ConfigEntry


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

    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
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


async def _async_reload(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
