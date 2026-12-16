"""Tests for the config flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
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
    assert result["options"] == {"water_type": "lake", "vuoksi_watershed": False}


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
        result["flow_id"], {"water_type": "river", "vuoksi_watershed": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"water_type": "river", "vuoksi_watershed": True}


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
