"""Diagnostics for Kalavahti (location coordinates are redacted)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant

from .data import get_data

TO_REDACT = {CONF_LATITUDE, CONF_LONGITUDE}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a location."""
    runtime = entry.runtime_data
    bite = runtime.bite.data
    data = get_data(hass)
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "rules_source_checked": data.rules_checked,
        "bite": {
            "last_update_success": runtime.bite.last_update_success,
            "index": bite.now.value if bite else None,
            "scores": bite.now.scores if bite else None,
            "water_station": bite.water_station.name
            if bite and bite.water_station
            else None,
        },
        "water": {
            "last_update_success": runtime.water.last_update_success,
            "class": runtime.water.data.water_class,
            "colour": runtime.water.data.colour,
            "secchi": runtime.water.data.secchi,
        },
        "restrictions": {
            "last_update_success": runtime.restrictions.last_update_success,
            "count": len(runtime.restrictions.data or []),
            "rules": sorted(
                {rule.name for r in runtime.restrictions.data or [] for rule in r.rules}
            ),
        },
    }
