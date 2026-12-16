"""Tests for the national rule table."""

from datetime import date

import pytest

from custom_components.kalavahti.rules import (
    API_TEXT_AT_VERIFY,
    Place,
    changed_species,
    evaluate,
)

SOUTH_LAKE = Place(latitude=61.5)
SOUTH_RIVER = Place(latitude=61.5, water_type="river")
SEA = Place(latitude=60.2, water_type="sea")
LAPLAND = Place(latitude=68.0)
SAIMAA = Place(latitude=61.3, vuoksi=True, lake_name="Saimaa")
INARI = Place(latitude=69.0, lake_name="Inarijärvi l. Anarjävri")


def protected(place: Place, day: date) -> dict[str, str | None]:
    return {p.slug: p.partial for p in evaluate(place, day).protected}


def sizes(place: Place) -> dict[str, int]:
    return {s.slug: s.cm for s in evaluate(place, date(2026, 12, 16)).sizes}


def test_winter_lake_south() -> None:
    """In December on a southern lake: eel closed, fin-intact trout protected."""
    assert protected(SOUTH_LAKE, date(2026, 12, 16)) == {
        "ankerias": None,
        "taimen": "rasvaevällinen",
    }


def test_eel_open_only_in_july() -> None:
    """Eel is closed 1.8.–30.6. inland, and always for recreation at sea."""
    assert "ankerias" not in protected(SOUTH_LAKE, date(2026, 7, 15))
    assert "ankerias" in protected(SOUTH_LAKE, date(2026, 6, 30))
    assert "ankerias" in protected(SOUTH_LAKE, date(2026, 8, 1))
    assert "ankerias" in protected(SEA, date(2026, 7, 15))


def test_grayling_spring_closure() -> None:
    """Grayling 1.4.–31.5. south of 67°N inland, all year at sea, none in Lapland."""
    assert "harjus" in protected(SOUTH_LAKE, date(2026, 4, 1))
    assert "harjus" not in protected(SOUTH_LAKE, date(2026, 6, 1))
    assert "harjus" in protected(SEA, date(2026, 8, 1))
    assert "harjus" not in protected(LAPLAND, date(2026, 5, 1))


def test_river_autumn_closures() -> None:
    """Salmon, trout and whitefish close in rivers 1.9.–30.11."""
    got = protected(SOUTH_RIVER, date(2026, 10, 1))
    assert {"lohi", "siika", "jarvilohi"} <= set(got)
    assert got["taimen"] is None  # whole species closed in the river season
    assert "lohi" not in protected(SOUTH_LAKE, date(2026, 10, 1))


def test_lamprey() -> None:
    """Lamprey closed 1.4.–15.8. everywhere."""
    assert "nahkiainen" in protected(SEA, date(2026, 8, 15))
    assert "nahkiainen" not in protected(SEA, date(2026, 8, 16))


def test_vuoksi_char_and_landlocked_salmon() -> None:
    """Saimaa: char closed in autumn, fin-intact landlocked salmon always."""
    got = protected(SAIMAA, date(2026, 10, 1))
    assert got["nieria"] is None
    assert got["jarvilohi"] == "rasvaevällinen"
    assert sizes(SAIMAA)["nieria"] == 60
    assert evaluate(SAIMAA, date(2026, 1, 1)).notes["nieria"]


def test_size_limits() -> None:
    """Sizes depend on latitude and water."""
    assert sizes(SOUTH_LAKE) == {
        "harjus": 35,
        "jarvilohi": 60,
        "kuha": 42,
        "lohi": 60,
        "taimen": 60,
    }
    assert sizes(LAPLAND)["harjus"] == 30
    assert sizes(LAPLAND)["taimen"] == 50
    assert sizes(INARI)["nieria"] == 45
    assert "harjus" not in sizes(SEA)
    assert sizes(Place(latitude=65.0, water_type="sea"))["lohi"] == 50


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 12, 16), date(2027, 4, 1)),  # next: grayling and lamprey start
        (date(2026, 7, 15), date(2026, 8, 1)),  # eel closes again
        (date(2026, 4, 10), date(2026, 6, 1)),  # grayling opens
    ],
)
def test_next_change(day: date, expected: date) -> None:
    """Next rule change is the earliest start or end of a closure."""
    assert evaluate(SOUTH_LAKE, day).next_change == expected


def _rows(**over: tuple[str, str]) -> list[dict[str, str]]:
    texts = {**API_TEXT_AT_VERIFY, **over}
    return [
        {"slug": k, "pyyntimitta": v[0], "rauhoitusaika": v[1]}
        for k, v in texts.items()
    ]


def test_changed_species_none() -> None:
    """Unchanged API means no repair issue."""
    assert changed_species(_rows()) == []


def test_changed_species_detects_edit_and_new() -> None:
    """Edited texts and newly regulated species are reported."""
    rows = _rows(kuha=("45 cm", "ei valtakunnallista rauhoitusaikaa"))
    rows.append(
        {
            "slug": "hauki",
            "pyyntimitta": "40 cm",
            "rauhoitusaika": "ei valtakunnallista rauhoitusaikaa",
        }
    )
    assert changed_species(rows) == ["kuha", "hauki"]
