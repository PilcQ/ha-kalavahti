"""Tests for the lure recommendations and their sensor."""

from __future__ import annotations

from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.kalavahti.api import SuomenkalatError
from custom_components.kalavahti.const import DOMAIN
from custom_components.kalavahti.lures import (
    METHODS,
    PALETTES,
    Conditions,
    methods,
    reasons,
    summary,
)
from custom_components.kalavahti.rules import Place, evaluate
from custom_components.kalavahti.water import WATER_CLASSES, WaterQuality

from .conftest import LAKES

SUMMER = date(2027, 7, 1)
WINTER = date(2027, 1, 15)
CARD = Path("custom_components/kalavahti/www/kalavahti-card.js")


def _listed(day: date = SUMMER, water: str = "lake", **kwargs):
    c = Conditions(
        day=day,
        water_type=water,
        water_class=kwargs.pop("water_class", "dark"),
        quality=kwargs.pop("quality", WaterQuality()),
        **kwargs,
    )
    return methods(c, evaluate(Place(61.5, water), day))


def _pick(listed, method: str, fish: str):
    picks = next(m for m in listed if m["key"] == method)["picks"]
    return next(p for p in picks if p["slug"] == fish)


def test_water_colour_changes_colour_and_depth() -> None:
    """Orange and shallower in dark water, natural and deeper in clear water."""
    dark = _pick(_listed(), "casting", "kuha")
    clear = _pick(_listed(water_class="clear"), "casting", "kuha")
    assert "Oranssi" in dark["colour"]
    assert "luonnollinen" in clear["colour"]
    assert dark["depth_m"] == [3, 5]
    assert clear["depth_m"] == [5, 8]
    assert dark["min_size_cm"] == 42


def test_depth_follows_lake_light_and_cold() -> None:
    """Never deeper than the lake; zander rises at dusk and sinks in the cold."""
    shallow = _listed(water_class="clear", quality=WaterQuality(max_depth=2.5))
    for method in shallow:
        for pick in method["picks"]:
            low, high = pick["depth_m"]
            assert 0 < low <= high <= 2.5
    assert _pick(_listed(dim=True), "casting", "kuha")["depth_m"] == [2, 3.5]
    cold = _pick(_listed(water_temp=5), "casting", "kuha")
    assert cold["depth_m"] == [5, 7]
    assert "tauko" in cold["how"]


def test_methods_by_water_and_season() -> None:
    """No ice fishing in July, no nets or trolling in a river."""
    assert [m["key"] for m in _listed()] == ["casting", "fly", "trolling", "net"]
    assert [m["key"] for m in _listed(water="river")] == ["casting", "fly"]
    assert {m["mode"] for m in _listed(WINTER)} == {"open_water", "ice"}
    assert {m["mode"] for m in _listed(WINTER, "river")} == {"open_water"}
    sea = _listed(water="sea")
    assert "kirjolohi" not in {p["slug"] for m in sea for p in m["picks"]}


def test_protected_species_are_left_out() -> None:
    """A species that is fully protected today is never recommended."""
    ev = evaluate(Place(61.5), SUMMER)
    from custom_components.kalavahti.rules import Protection

    ev.protected.append(Protection("kuha", "Kuha", "rauhoitusaika", None, None))
    c = Conditions(SUMMER, "lake", "dark", WaterQuality())
    listed = methods(c, ev)
    assert "kuha" not in {p["slug"] for m in listed for p in m["picks"]}


def test_seal_note_only_in_vuoksi() -> None:
    """Nets endanger the Saimaa ringed seal."""
    notes = {m["key"]: m["note"] for m in _listed(vuoksi=True)}
    assert "norpan" in notes["net"]
    assert notes["casting"] is None
    assert not any(m["note"] for m in _listed())


def test_reasons_say_what_was_assumed() -> None:
    """Unknown water and a missing temperature are said aloud."""
    c = Conditions(SUMMER, "lake", None, WaterQuality(), dim=True, wind=9)
    texts = " ".join(r["text"] for r in reasons(c))
    assert "ei ole mittauksia" in texts
    assert "arvioitu vuodenajasta" in texts
    assert {r["title"] for r in reasons(c)} == {"Vesi", "Valo", "Lämpötila", "Tuuli"}


def test_summary_takes_the_best_species() -> None:
    """The species that bites best now, from the season's first method."""
    listed = _listed(WINTER)
    assert summary(listed, False, {"kuha": 10, "hauki": 80}).startswith("Hauki: Lus")
    assert summary(listed, True, {"kuha": 60}).startswith("Kuha: Tasapaino")
    assert summary([], True, {}) is None


def test_card_knows_every_method_shape_and_species() -> None:
    """The card has a picture and a label for everything the backend sends."""
    card = CARD.read_text(encoding="utf-8")
    for method in METHODS:
        assert re.search(rf"\b{method.key}: \"{method.name}\"", card)
        for gear in method.gear:
            assert f"  {gear.shape}: (a, b, c) =>" in card
            assert gear.fish in card
            assert set(PALETTES[gear.palette]) == set(WATER_CLASSES)
    for name in WATER_CLASSES:
        assert re.search(rf"^  {name}: \[", card, re.M)


# --- sensor ---------------------------------------------------------------------


async def _setup(hass: HomeAssistant, lake=None, **options) -> MockConfigEntry:
    data = {"name": "Koti", "latitude": 61.5, "longitude": 24.0, "lake_name": None}
    if lake:
        data |= {
            "latitude": lake.latitude,
            "longitude": lake.longitude,
            "lake_name": lake.name,
        }
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Koti",
        unique_id=lake.key if lake else None,
        data=data,
        options={"water_type": "lake", "vuoksi_watershed": False, **options},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def _state(hass: HomeAssistant, entry: MockConfigEntry):
    return hass.states.get(
        er.async_get(hass).async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_lure"
        )
    )


@pytest.mark.freeze_time("2026-12-16 10:20:00+00:00")
async def test_lure_sensor(
    hass: HomeAssistant,
    mock_lakes: AsyncMock,
    mock_vesla: AsyncMock,
    hass_storage,
) -> None:
    """The lake's size limits the search, its depth the recommendation."""
    await hass.config.async_set_time_zone("Europe/Helsinki")
    entry = await _setup(hass, LAKES[3])
    st = _state(hass, entry)
    assert ": " in st.state
    assert st.attributes["water_class"] == "dark"
    assert st.attributes["secchi_m"] == 1.2
    assert st.attributes["max_depth_m"] == 65
    # At the lake, in Home Assistant's time zone.
    assert st.attributes["sunrise"].startswith("2026-12-16T")
    assert st.attributes["sunrise"] < st.attributes["sunset"]
    assert st.attributes["sun_up_all_day"] is None
    assert mock_vesla.call_args.args[0] == "Näsijärvi"
    assert 25 < mock_vesla.call_args.args[3] < 35
    # Fits in the state machine's attribute limit even if it were recorded.
    assert len(json.dumps(dict(st.attributes))) < 16384

    # Saved: a restart does not ask again.
    assert f"{DOMAIN}.water.{entry.entry_id}" in hass_storage
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_vesla.call_count == 1
    assert _state(hass, entry).attributes["water_class"] == "dark"

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert f"{DOMAIN}.water.{entry.entry_id}" not in hass_storage


async def test_monthly_refresh_and_outage(
    hass: HomeAssistant, mock_vesla: AsyncMock, freezer
) -> None:
    """Asked again after a month; an outage keeps the earlier answer."""
    entry = await _setup(hass)
    mock_vesla.side_effect = SuomenkalatError("down")
    freezer.tick(timedelta(days=31))
    async_fire_time_changed(hass, datetime.now().astimezone())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert mock_vesla.call_count == 2
    assert _state(hass, entry).attributes["water_class"] == "dark"


async def test_works_without_water_or_weather(
    hass: HomeAssistant,
    mock_vesla: AsyncMock,
    mock_weather_apis: dict[str, AsyncMock],
) -> None:
    """Both services down: general advice that says so."""
    mock_vesla.side_effect = SuomenkalatError("down")
    mock_weather_apis["weather"].side_effect = SuomenkalatError("down")
    entry = await _setup(hass)
    st = _state(hass, entry)
    assert st.attributes["water_class"] is None
    assert st.attributes["methods"]
    assert "ei ole mittauksia" in st.attributes["reasons"][0]["text"]


async def test_chosen_colour_wins(hass: HomeAssistant, mock_vesla: AsyncMock) -> None:
    """The user knows the water better than an old sample."""
    entry = await _setup(hass, water_colour="clear")
    st = _state(hass, entry)
    assert st.attributes["water_class"] == "clear"
    assert st.attributes["water_class_chosen"] is True


async def test_river_is_not_looked_up(
    hass: HomeAssistant, mock_vesla: AsyncMock
) -> None:
    """Only lakes have a lake's water quality."""
    entry = await _setup(hass, water_type="river")
    mock_vesla.assert_not_called()
    assert _state(hass, entry).attributes["water_class"] is None
