"""Constants for Kalavahti."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "kalavahti"
NAME: Final = "Kalavahti"

API_BASE: Final = "https://suomenkalat.fi/api/v1"
ATTRIBUTION: Final = (
    "Data: Suomenkalat.fi (CC BY 4.0), SYKE Järvirekisteri (CC BY 4.0). "
    "Tarkista alueelliset rajoitukset: kalastusrajoitus.fi"
)
RESTRICTIONS_URL: Final = "https://kalastusrajoitus.fi/"

# Config entry data keys
CONF_SOURCE_TYPE: Final = "source_type"
CONF_LAKE_NAME: Final = "lake_name"
CONF_LAKE_MUNICIPALITY: Final = "lake_municipality"
CONF_WATER_TYPE: Final = "water_type"
CONF_VUOKSI: Final = "vuoksi_watershed"
CONF_WATER_COLOUR: Final = "water_colour"
WATER_COLOUR_AUTO: Final = "auto"

SOURCE_HOME: Final = "home"
SOURCE_LAKE: Final = "lake"
SOURCE_PLACE: Final = "place"

WATER_LAKE: Final = "lake"
WATER_RIVER: Final = "river"
WATER_SEA: Final = "sea"
WATER_TYPES: Final = [WATER_LAKE, WATER_RIVER, WATER_SEA]

NEAREST_LAKES_LIMIT: Final = 12
LAKE_SEARCH_LIMIT: Final = 25

# Suomenkalat.fi asks clients to fetch each file once and keep it.
LAKES_REFRESH: Final = timedelta(days=7)
RULES_REFRESH: Final = timedelta(hours=12)

# Bundled dashboard card
CARD_URL_BASE: Final = "/kalavahti_static"
CARD_FILENAME: Final = "kalavahti-card.js"
