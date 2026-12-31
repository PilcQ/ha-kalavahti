"""Config flow for Kalavahti.

Each config entry is one fishing location: the Home Assistant home, a lake
found by name, or any other place such as a summer cottage picked on a map.
"""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_LATITUDE, CONF_LOCATION, CONF_LONGITUDE, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    LocationSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
import voluptuous as vol

from .api import Lake, SuomenkalatError, nearest_lakes, search_lakes, shore_km
from .const import (
    CONF_LAKE_MUNICIPALITY,
    CONF_LAKE_NAME,
    CONF_SOURCE_TYPE,
    CONF_VUOKSI,
    CONF_WATER_COLOUR,
    CONF_WATER_TYPE,
    DOMAIN,
    LAKE_SEARCH_LIMIT,
    NEAREST_LAKES_LIMIT,
    SOURCE_HOME,
    SOURCE_LAKE,
    SOURCE_PLACE,
    WATER_COLOUR_AUTO,
    WATER_LAKE,
    WATER_TYPES,
)
from .data import get_data
from .water import WATER_CLASSES

CONF_LAKE = "lake"
CONF_QUERY = "query"
NO_LAKE = "__none__"
SEARCH = "__search__"

_SPECIAL_LABELS = {
    "fi": {
        SEARCH: "🔍 Hae järveä nimellä…",
        NO_LAKE: "📍 Ei järveä – käytä valittua sijaintia",
    },
    "en": {
        SEARCH: "🔍 Search a lake by name…",
        NO_LAKE: "📍 No lake – use the chosen location",
    },
}


def _water_schema(
    water_type: str, vuoksi: bool, colour: str = WATER_COLOUR_AUTO
) -> dict[Any, Any]:
    return {
        vol.Required(CONF_WATER_TYPE, default=water_type): SelectSelector(
            SelectSelectorConfig(
                options=WATER_TYPES,
                translation_key=CONF_WATER_TYPE,
                mode=SelectSelectorMode.LIST,
            )
        ),
        vol.Required(CONF_WATER_COLOUR, default=colour): SelectSelector(
            SelectSelectorConfig(
                options=[WATER_COLOUR_AUTO, *WATER_CLASSES],
                translation_key=CONF_WATER_COLOUR,
                mode=SelectSelectorMode.DROPDOWN,
            )
        ),
        vol.Required(CONF_VUOKSI, default=vuoksi): BooleanSelector(),
    }


class KalavahtiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a fishing location."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialise flow state."""
        self._source_type = SOURCE_HOME
        self._latitude: float | None = None
        self._longitude: float | None = None
        self._name: str | None = None
        self._lake: Lake | None = None
        self._candidates: dict[str, Lake] = {}
        self._origin: tuple[float, float] | None = None

    def _special(self, value: str) -> str:
        lang = "fi" if (self.hass.config.language or "").startswith("fi") else "en"
        return _SPECIAL_LABELS[lang][value]

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return KalavahtiOptionsFlow()

    async def _lakes(self) -> list[Lake]:
        return await get_data(self.hass).async_get_lakes()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose how the location is given."""
        return self.async_show_menu(
            step_id="user", menu_options=[SOURCE_HOME, SOURCE_LAKE, SOURCE_PLACE]
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move an existing location to another lake or place."""
        return self.async_show_menu(
            step_id="reconfigure",
            menu_options=[SOURCE_HOME, SOURCE_LAKE, SOURCE_PLACE],
        )

    async def async_step_home(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Use Home Assistant's home location."""
        self._source_type = SOURCE_HOME
        self._latitude = self.hass.config.latitude
        self._longitude = self.hass.config.longitude
        self._name = self.hass.config.location_name or "Koti"
        return await self.async_step_pick_lake()

    async def async_step_place(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick any place on a map, for example a summer cottage."""
        if user_input is not None:
            self._source_type = SOURCE_PLACE
            self._name = user_input[CONF_NAME]
            self._latitude = user_input[CONF_LOCATION][CONF_LATITUDE]
            self._longitude = user_input[CONF_LOCATION][CONF_LONGITUDE]
            return await self.async_step_pick_lake()

        name: Any = vol.UNDEFINED
        latitude = self.hass.config.latitude
        longitude = self.hass.config.longitude
        if self.source == SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            name = entry.title
            latitude = entry.data[CONF_LATITUDE]
            longitude = entry.data[CONF_LONGITUDE]
        return self.async_show_form(
            step_id="place",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=name): TextSelector(),
                    vol.Required(
                        CONF_LOCATION,
                        default={CONF_LATITUDE: latitude, CONF_LONGITUDE: longitude},
                    ): LocationSelector(),
                }
            ),
        )

    async def async_step_pick_lake(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Offer the nearest lakes for the chosen coordinates."""
        assert self._latitude is not None and self._longitude is not None
        if user_input is not None:
            choice = user_input[CONF_LAKE]
            if choice == SEARCH:
                self._origin = (self._latitude, self._longitude)
                return await self.async_step_lake()
            self._lake = self._candidates.get(choice)
            if self._lake:
                self._latitude = self._lake.latitude
                self._longitude = self._lake.longitude
            return await self.async_step_details()

        try:
            lakes = await self._lakes()
        except SuomenkalatError:
            return self.async_abort(reason="cannot_connect")

        nearest = await self.hass.async_add_executor_job(
            nearest_lakes, lakes, self._latitude, self._longitude, NEAREST_LAKES_LIMIT
        )
        self._candidates = {lake.key: lake for lake, _ in nearest}
        options = [
            SelectOptionDict(value=lake.key, label=f"{lake.label} · {km:.1f} km")
            for lake, km in nearest
        ]
        options.append(SelectOptionDict(value=SEARCH, label=self._special(SEARCH)))
        options.append(SelectOptionDict(value=NO_LAKE, label=self._special(NO_LAKE)))
        return self.async_show_form(
            step_id="pick_lake",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_LAKE, default=options[0]["value"]
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=options, mode=SelectSelectorMode.LIST
                        )
                    )
                }
            ),
        )

    async def async_step_lake(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Search a lake by name or municipality."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                lakes = await self._lakes()
            except SuomenkalatError:
                return self.async_abort(reason="cannot_connect")
            found = await self.hass.async_add_executor_job(
                search_lakes, lakes, user_input[CONF_QUERY], LAKE_SEARCH_LIMIT
            )
            if found:
                if self._origin is None:
                    self._source_type = SOURCE_LAKE
                self._candidates = {lake.key: lake for lake in found}
                return await self.async_step_lake_results()
            errors["base"] = "no_lakes_found"

        return self.async_show_form(
            step_id="lake",
            data_schema=vol.Schema({vol.Required(CONF_QUERY): TextSelector()}),
            errors=errors,
        )

    async def async_step_lake_results(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose one of the matching lakes."""
        if user_input is not None:
            self._lake = self._candidates[user_input[CONF_LAKE]]
            self._latitude = self._lake.latitude
            self._longitude = self._lake.longitude
            self._name = self._lake.name
            return await self.async_step_details()

        def label(lake: Lake) -> str:
            if self._origin is None:
                return lake.label
            km = shore_km(lake, *self._origin)
            return f"{lake.label} · {km:.1f} km"

        options = [
            SelectOptionDict(value=key, label=label(lake))
            for key, lake in self._candidates.items()
        ]
        return self.async_show_form(
            step_id="lake_results",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LAKE): SelectSelector(
                        SelectSelectorConfig(
                            options=options, mode=SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
        )

    async def async_step_details(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name the location and describe the water."""
        assert self._latitude is not None and self._longitude is not None
        unique = (
            self._lake.key
            if self._lake
            else f"{self._latitude:.4f},{self._longitude:.4f}"
        )
        entry = (
            self._get_reconfigure_entry() if self.source == SOURCE_RECONFIGURE else None
        )
        if user_input is not None:
            await self.async_set_unique_id(unique)
            if entry is None or entry.unique_id != unique:
                self._abort_if_unique_id_configured()
            data = {
                CONF_SOURCE_TYPE: self._source_type,
                CONF_NAME: user_input[CONF_NAME],
                CONF_LATITUDE: self._latitude,
                CONF_LONGITUDE: self._longitude,
                CONF_LAKE_NAME: self._lake.name if self._lake else None,
                CONF_LAKE_MUNICIPALITY: self._lake.municipality if self._lake else None,
            }
            options = {
                CONF_WATER_TYPE: user_input[CONF_WATER_TYPE],
                CONF_VUOKSI: user_input[CONF_VUOKSI],
                CONF_WATER_COLOUR: user_input[CONF_WATER_COLOUR],
            }
            if entry is not None:
                self.hass.config_entries.async_update_entry(
                    entry,
                    unique_id=unique,
                    title=user_input[CONF_NAME],
                    data=data,
                    options=options,
                )
                # A loaded entry reloads itself through its update listener.
                if not entry.update_listeners:
                    self.hass.config_entries.async_schedule_reload(entry.entry_id)
                return self.async_abort(reason="reconfigure_successful")
            return self.async_create_entry(
                title=user_input[CONF_NAME], data=data, options=options
            )

        default_name = self._lake.name if self._lake else (self._name or "Kalapaikka")
        water_type, vuoksi, colour = WATER_LAKE, False, WATER_COLOUR_AUTO
        if entry is not None:
            water_type = entry.options.get(CONF_WATER_TYPE, WATER_LAKE)
            vuoksi = entry.options.get(CONF_VUOKSI, False)
            if entry.unique_id == unique:
                default_name = entry.title
                colour = entry.options.get(CONF_WATER_COLOUR, WATER_COLOUR_AUTO)
        return self.async_show_form(
            step_id="details",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default=default_name): TextSelector(),
                    **_water_schema(water_type, vuoksi, colour),
                }
            ),
        )


class KalavahtiOptionsFlow(OptionsFlow):
    """Change the water description of a location."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        opts = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                _water_schema(
                    opts.get(CONF_WATER_TYPE, WATER_LAKE),
                    opts.get(CONF_VUOKSI, False),
                    opts.get(CONF_WATER_COLOUR, WATER_COLOUR_AUTO),
                )
            ),
        )
