"""Kalavahti: Finnish fishing rules, bite index and restriction areas."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .data import get_data
from .frontend import async_register_card

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# Sensors arrive in v0.1 (rules), v0.2 (bite index) and v1.0 (restrictions).
PLATFORMS: list[Platform] = []

type KalavahtiConfigEntry = ConfigEntry


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the bundled dashboard card."""
    get_data(hass)
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> bool:
    """Set up one fishing location."""
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> bool:
    """Unload a location."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: KalavahtiConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
