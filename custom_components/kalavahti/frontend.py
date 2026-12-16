"""Serve and register the bundled Kalavahti dashboard card.

The card ships inside the integration, so installing or updating the
integration always installs the matching card. No separate resource needed.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import CARD_FILENAME, CARD_URL_BASE, DOMAIN

FRONTEND_DIR = Path(__file__).parent / "www"
_REGISTERED = f"{DOMAIN}_card_registered"


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card JS and load it on every dashboard, once per HA run."""
    if hass.data.get(_REGISTERED):
        return
    hass.data[_REGISTERED] = True

    integration = await async_get_integration(hass, DOMAIN)
    version = integration.version or "dev"

    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL_BASE, str(FRONTEND_DIR), cache_headers=False)]
    )
    if "frontend" not in hass.config.components:
        return
    # The version query busts browser caches after an update.
    add_extra_js_url(hass, f"{CARD_URL_BASE}/{CARD_FILENAME}?v={version}")
