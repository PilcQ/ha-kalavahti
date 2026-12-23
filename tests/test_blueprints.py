"""The blueprints load and notify at the right time."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import load_yaml_dict, substitute
import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

ROOT = Path(__file__).parents[1]
FOLDER = ROOT / "blueprints/automation/kalavahti"
FILES = sorted(FOLDER.glob("*.yaml"))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_blueprint_is_valid_and_documented(path: Path) -> None:
    """Home Assistant accepts it, and the README has its import link."""
    blueprint = Blueprint(
        load_yaml_dict(path),
        expected_domain="automation",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    url = blueprint.metadata["source_url"]
    assert url.endswith(str(path.relative_to(ROOT)))
    assert f"blueprint_url={quote(url, safe='')}" in (ROOT / "README.md").read_text()


async def start(hass: HomeAssistant, name: str, **inputs: Any) -> list:
    """Run the blueprint. An event with the same content replaces the phone."""
    raw = load_yaml_dict(FOLDER / name)
    defaults = {
        key: value["default"]
        for key, value in raw.pop("blueprint")["input"].items()
        if "default" in value
    }
    config = substitute(raw, {**defaults, "notify_device": "phone", **inputs})
    notify = config["actions"][-1]
    assert notify["device_id"] == "phone"
    config["actions"][-1] = {
        "event": "notified",
        "event_data": {
            "title": notify["title"],
            "message": notify["message"],
            **notify["data"],
        },
    }
    assert await async_setup_component(hass, "automation", {"automation": config})
    await hass.async_block_till_done()
    assert len(hass.states.async_entity_ids("automation")) == 1
    return async_capture_events(hass, "notified")


SENSOR = "sensor.mokki_rauhoitetut_lajit_tanaan"


async def settle() -> None:
    """Let the automation run. async_block_till_done would wait for its wait_for_trigger."""
    for _ in range(20):
        await asyncio.sleep(0)


def protect(hass: HomeAssistant, *species: tuple[str, str | None]) -> None:
    """Set the sensor as the integration does."""
    hass.states.async_set(
        SENSOR,
        str(len(species)),
        {
            "species": [{"name": name, "only": only} for name, only in species],
            "names": ", ".join(
                f"{name} ({only})" if only else name for name, only in species
            ),
        },
    )


async def stop(hass: HomeAssistant) -> None:
    """Remove the daily time trigger, which would outlive the test."""
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )


async def move(hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: str) -> None:
    """Move the clock."""
    freezer.move_to(when)
    async_fire_time_changed(hass)
    await settle()


async def test_waits_for_the_morning(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The change at midnight is told at the chosen time."""
    await hass.config.async_set_time_zone("Europe/Helsinki")
    await move(hass, freezer, "2026-05-31T23:00:00+03:00")
    events = await start(hass, "rauhoitus_muuttui.yaml", protected_sensor=SENSOR)
    protect(hass, ("Kuha", None), ("Harjus", None))
    await settle()
    await move(hass, freezer, "2026-06-01T00:00:05+03:00")
    protect(hass, ("Harjus", None), ("Taimen", "rasvaevällinen"))
    await settle()
    assert events == []
    await move(hass, freezer, "2026-06-01T08:00:01+03:00")
    assert [e.data["message"] for e in events] == [
        "Rauhoitus alkoi: Taimen (rasvaevällinen). Rauhoitus päättyi: Kuha"
    ]


async def test_quiet_after_restart(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """No notification when the value comes back or nothing is protected any more or less."""
    await hass.config.async_set_time_zone("Europe/Helsinki")
    await move(hass, freezer, "2026-06-01T07:00:00+03:00")
    events = await start(hass, "rauhoitus_muuttui.yaml", protected_sensor=SENSOR)
    for _ in range(2):
        protect(hass, ("Kuha", None))
        await settle()
        hass.states.async_set(SENSOR, "unavailable")
        await settle()
    await move(hass, freezer, "2026-06-01T08:00:01+03:00")
    assert events == []

    protect(hass)  # ei yhtään rauhoitettua
    await settle()
    protect(hass, ("Kuha", None))
    await settle()
    await move(hass, freezer, "2026-06-02T08:00:01+03:00")
    assert [e.data["message"] for e in events] == ["Rauhoitus alkoi: Kuha"]


BITE = "sensor.mokki_syonti_indeksi"


def forecast(hass: HomeAssistant, start: str, good: set[int]) -> None:
    """48 hours from `start`: index 80 at the given offsets, otherwise 40."""
    first = datetime.fromisoformat(start)
    hours = [
        {
            "time": (first + timedelta(hours=h)).isoformat(),
            "index": 80 if h in good else 40,
        }
        for h in range(48)
    ]
    hass.states.async_set(BITE, "40", {"forecast": hours})


@pytest.mark.parametrize(
    ("good", "message"),
    [
        ({13, 14}, "Hyvä keli huomenna klo 7.00–9.00, indeksi 80"),
        ({2, 3}, "Hyvä keli tänään klo 20.00–22.00, indeksi 80"),
        ({8, 9}, None),  # 2–4 at night
        ({13}, None),  # one hour only: mean 60
        ({37, 38}, None),  # the day after tomorrow
    ],
)
async def test_good_weather(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    good: set[int],
    message: str | None,
) -> None:
    """Tells about a good two-hour period in the next 24 hours."""
    await hass.config.async_set_time_zone("Europe/Helsinki")
    await move(hass, freezer, "2026-12-23T17:59:00+02:00")
    events = await start(hass, "hyva_keli.yaml", bite_sensor=BITE)
    forecast(hass, "2026-12-23T16:00:00+00:00", good)
    await move(hass, freezer, "2026-12-23T18:00:00+02:00")
    await settle()
    await stop(hass)
    assert [e.data["message"] for e in events] == ([message] if message else [])


async def test_good_weather_quiet_when_unavailable(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """No forecast, no notification."""
    await move(hass, freezer, "2026-12-23T17:59:00+00:00")
    events = await start(hass, "hyva_keli.yaml", bite_sensor=BITE)
    hass.states.async_set(BITE, "unavailable")
    await move(hass, freezer, "2026-12-23T18:00:00+00:00")
    await settle()
    await stop(hass)
    assert events == []
