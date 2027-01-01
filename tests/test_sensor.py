"""Tests for the rule sensors and the repair issue."""

from __future__ import annotations

from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.kalavahti.const import DOMAIN

from .conftest import rules_payload


async def _setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Mökki",
        data={"name": "Mökki", "latitude": 61.5, "longitude": 24.0, "lake_name": None},
        options={"water_type": "lake", "vuoksi_watershed": False, **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def _state(hass: HomeAssistant, entry: MockConfigEntry, key: str):
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_{key}"
    )
    return hass.states.get(entity_id)


@pytest.mark.freeze_time("2026-12-16 10:00:00+02:00")
async def test_sensors(hass: HomeAssistant) -> None:
    """Sensors show today's protections, sizes and the next change."""
    await hass.config.async_set_time_zone("Europe/Helsinki")
    entry = await _setup(hass)

    prot = _state(hass, entry, "protected_species")
    assert prot.state == "2"
    assert prot.attributes["names"] == "Ankerias, Taimen (rasvaevällinen)"
    assert prot.attributes["species"][0]["until"] == "2027-06-30"
    assert prot.attributes["species"][0]["rule_text"].startswith("1.8.–30.6.")
    assert prot.attributes["source_checked"] == "25.7.2026"
    assert "Suomenkalat.fi" in prot.attributes["attribution"]

    size = _state(hass, entry, "size_limits")
    assert size.state == "5"
    assert "Kuha 42 cm" in size.attributes["summary"]

    assert _state(hass, entry, "next_rule_change").state == "2027-04-01"
    assert not ir.async_get(hass).async_get_issue(DOMAIN, "rules_source_changed")


@pytest.mark.freeze_time("2026-03-31 12:00:00+03:00")
async def test_midnight_rollover(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """At midnight the grayling and lamprey closures start."""
    await hass.config.async_set_time_zone("Europe/Helsinki")
    entry = await _setup(hass)
    assert _state(hass, entry, "protected_species").state == "2"

    freezer.move_to("2026-04-01 00:00:06+03:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    names = _state(hass, entry, "protected_species").attributes["names"]
    assert "Harjus" in names and "Nahkiainen" in names


async def test_repair_issue_when_source_changes(
    hass: HomeAssistant, mock_rules_api: AsyncMock
) -> None:
    """A changed rule text at the source raises a repair issue."""
    mock_rules_api.return_value = rules_payload(
        kuha=("45 cm", "ei valtakunnallista rauhoitusaikaa")
    )
    await _setup(hass)
    issue = ir.async_get(hass).async_get_issue(DOMAIN, "rules_source_changed")
    assert issue is not None
    assert issue.translation_placeholders["species"] == "kuha"
