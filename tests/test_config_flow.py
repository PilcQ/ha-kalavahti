"""Tests for the config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.kalavahti.api import SuomenkalatError
from custom_components.kalavahti.const import DOMAIN

from .conftest import LAKES


async def _start(hass: HomeAssistant, option: str):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": option}
    )


async def test_home_flow(hass: HomeAssistant, mock_lakes: AsyncMock) -> None:
    """Home location offers nearest lakes and creates an entry."""
    hass.config.latitude, hass.config.longitude = 61.5, 23.7
    result = await _start(hass, "home")
    assert result["step_id"] == "pick_lake"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lake": LAKES[1].key}
    )
    assert result["step_id"] == "details"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Koti", "water_type": "lake", "vuoksi_watershed": False},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Koti"
    assert result["data"]["lake_name"] == "Pyhäjärvi"
    assert result["data"]["source_type"] == "home"
    assert result["options"] == {
        "water_type": "lake",
        "vuoksi_watershed": False,
        "water_colour": "auto",
    }


async def test_place_flow_without_lake(
    hass: HomeAssistant, mock_lakes: AsyncMock
) -> None:
    """A cottage on the map can skip the lake and keep its coordinates."""
    result = await _start(hass, "place")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Mökki", "location": {"latitude": 62.0, "longitude": 27.0}},
    )
    assert result["step_id"] == "pick_lake"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lake": "__none__"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Mökki", "water_type": "sea", "vuoksi_watershed": False},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["latitude"] == 62.0
    assert result["data"]["lake_name"] is None
    assert result["result"].unique_id == "62.0000,27.0000"


async def test_lake_search_flow(hass: HomeAssistant, mock_lakes: AsyncMock) -> None:
    """Search finds lakes, an empty search shows an error."""
    result = await _start(hass, "lake")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": "xyzzy"}
    )
    assert result["errors"] == {"base": "no_lakes_found"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": "saimaa"}
    )
    assert result["step_id"] == "lake_results"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lake": LAKES[0].key}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Saimaa", "water_type": "lake", "vuoksi_watershed": True},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"]["vuoksi_watershed"] is True


async def test_duplicate_lake_aborts(
    hass: HomeAssistant, mock_lakes: AsyncMock
) -> None:
    """The same lake cannot be added twice."""
    MockConfigEntry(domain=DOMAIN, unique_id=LAKES[0].key).add_to_hass(hass)
    result = await _start(hass, "lake")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": "saimaa"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lake": LAKES[0].key}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Saimaa", "water_type": "lake", "vuoksi_watershed": True},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_cannot_connect(hass: HomeAssistant) -> None:
    """API failure aborts cleanly."""
    with patch(
        "custom_components.kalavahti.data.KalavahtiData.async_get_lakes",
        new=AsyncMock(side_effect=SuomenkalatError("down")),
    ):
        result = await _start(hass, "home")
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_options_flow(hass: HomeAssistant) -> None:
    """Water type can be changed later."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"name": "Koti", "latitude": 61.0, "longitude": 24.0},
        options={"water_type": "lake", "vuoksi_watershed": False},
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"water_type": "river", "vuoksi_watershed": True, "water_colour": "dark"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        "water_type": "river",
        "vuoksi_watershed": True,
        "water_colour": "dark",
    }


async def test_search_from_nearest_list(
    hass: HomeAssistant, mock_lakes: AsyncMock
) -> None:
    """The nearest list offers a name search that keeps the home source."""
    hass.config.latitude, hass.config.longitude = 61.5, 23.7
    result = await _start(hass, "home")
    values = [
        o["value"] for o in result["data_schema"].schema["lake"].config["options"]
    ]
    assert values[-2:] == ["__search__", "__none__"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lake": "__search__"}
    )
    assert result["step_id"] == "lake"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"query": "Näsi"}
    )
    labels = [
        o["label"] for o in result["data_schema"].schema["lake"].config["options"]
    ]
    assert labels[0].startswith("Näsijärvi (Tampere") and labels[0].endswith(" km")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lake": LAKES[3].key}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Näsijärvi", "water_type": "lake", "vuoksi_watershed": False},
    )
    assert result["data"]["source_type"] == "home"
    assert result["data"]["lake_name"] == "Näsijärvi"


async def _configured(hass: HomeAssistant, lake=LAKES[1]) -> MockConfigEntry:
    """A location that is set up and loaded."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Oma järvi",
        unique_id=lake.key,
        data={
            "source_type": "lake",
            "name": "Oma järvi",
            "latitude": lake.latitude,
            "longitude": lake.longitude,
            "lake_name": lake.name,
            "lake_municipality": lake.municipality,
        },
        options={"water_type": "river", "vuoksi_watershed": True},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.kalavahti.async_register_card", new=AsyncMock()):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.state is ConfigEntryState.LOADED
    return entry


async def _reconfigure_to(hass: HomeAssistant, entry: MockConfigEntry, lake):
    """Go through the reconfigure flow up to the details step."""
    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.MENU
    assert result["step_id"] == "reconfigure"
    for user_input in (
        {"next_step_id": "lake"},
        {"query": lake.name},
        {"lake": lake.key},
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], user_input
        )
    assert result["step_id"] == "details"
    return result


async def test_reconfigure_keeps_entities(
    hass: HomeAssistant, mock_lakes: AsyncMock
) -> None:
    """Another lake keeps the entry, device and entity IDs, and is reloaded once."""
    entry = await _configured(hass)
    entities = er.async_get(hass)
    before = {
        e.entity_id: e.unique_id
        for e in er.async_entries_for_config_entry(entities, entry.entry_id)
    }
    assert before
    old_runtime = entry.runtime_data

    result = await _reconfigure_to(hass, entry, LAKES[0])
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    assert defaults == {
        "name": "Saimaa",
        "water_type": "river",
        "vuoksi_watershed": True,
        "water_colour": "auto",
    }
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Saimaa", "water_type": "lake", "vuoksi_watershed": True},
    )
    await hass.async_block_till_done(wait_background_tasks=True)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert hass.config_entries.async_entries(DOMAIN) == [entry]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.title == "Saimaa"
    assert entry.unique_id == LAKES[0].key
    assert entry.data["lake_name"] == "Saimaa"
    assert entry.options == {
        "water_type": "lake",
        "vuoksi_watershed": True,
        "water_colour": "auto",
    }
    assert entry.runtime_data is not old_runtime
    assert entry.runtime_data.bite.latitude == LAKES[0].latitude
    assert {
        e.entity_id: e.unique_id
        for e in er.async_entries_for_config_entry(entities, entry.entry_id)
    } == before
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.name == "Saimaa"


async def test_reconfigure_same_lake(
    hass: HomeAssistant, mock_lakes: AsyncMock
) -> None:
    """The same lake is allowed and suggests the current name."""
    entry = await _configured(hass)
    result = await _reconfigure_to(hass, entry, LAKES[1])
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    assert defaults["name"] == "Oma järvi"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], defaults)
    assert result["reason"] == "reconfigure_successful"


async def test_reconfigure_to_configured_lake(
    hass: HomeAssistant, mock_lakes: AsyncMock
) -> None:
    """A lake that another entry uses is refused."""
    entry = await _configured(hass)
    MockConfigEntry(domain=DOMAIN, unique_id=LAKES[0].key).add_to_hass(hass)
    result = await _reconfigure_to(hass, entry, LAKES[0])
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Saimaa", "water_type": "lake", "vuoksi_watershed": True},
    )
    assert result["reason"] == "already_configured"
    assert entry.unique_id == LAKES[1].key


async def test_reconfigure_place_suggests_current_location(
    hass: HomeAssistant, mock_lakes: AsyncMock
) -> None:
    """The map opens at the current location."""
    entry = await _configured(hass)
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "place"}
    )
    defaults = {str(k): k.default() for k in result["data_schema"].schema}
    assert defaults == {
        "name": "Oma järvi",
        "location": {"latitude": 61.48, "longitude": 23.70},
    }
