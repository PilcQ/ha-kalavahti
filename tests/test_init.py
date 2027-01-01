"""Tests for setup, unload and the bundled card."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kalavahti.const import DOMAIN


async def test_setup_unload_and_card(hass: HomeAssistant, hass_client) -> None:
    """Entry loads, the card is served and registered, and the entry unloads."""
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Koti",
        data={"name": "Koti", "latitude": 61.0, "longitude": 24.0},
        options={"water_type": "lake", "vuoksi_watershed": False},
    )
    entry.add_to_hass(hass)
    hass.config.components.add("frontend")
    with patch("custom_components.kalavahti.frontend.add_extra_js_url") as add_js:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED

    client = await hass_client()
    resp = await client.get("/kalavahti_static/kalavahti-card.js")
    assert resp.status == 200
    assert "kalavahti-card" in await resp.text()

    add_js.assert_called_once()
    assert add_js.call_args.args[1].startswith("/kalavahti_static/kalavahti-card.js?v=")

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_last_removed_location_deletes_lake_list(
    hass: HomeAssistant, hass_storage
) -> None:
    entries = [MockConfigEntry(domain=DOMAIN, data={}) for _ in range(2)]
    for entry in entries:
        entry.add_to_hass(hass)
    hass_storage[f"{DOMAIN}.lakes"] = {
        "version": 1,
        "key": f"{DOMAIN}.lakes",
        "data": {},
    }
    await hass.config_entries.async_remove(entries[0].entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert f"{DOMAIN}.lakes" in hass_storage
    await hass.config_entries.async_remove(entries[1].entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert f"{DOMAIN}.lakes" not in hass_storage
