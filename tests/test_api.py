"""Tests for the lake helpers."""

from custom_components.kalavahti.api import (
    Lake,
    haversine_km,
    nearest_lakes,
    search_lakes,
    shore_km,
)

from .conftest import LAKES


def test_haversine_helsinki_tampere() -> None:
    """Helsinki to Tampere is about 160 km."""
    assert 155 < haversine_km(60.17, 24.94, 61.50, 23.76) < 165


def test_nearest_lakes_sorted() -> None:
    """Closest lake comes first."""
    result = nearest_lakes(LAKES, 61.5, 23.7, 2)
    assert [lake.name for lake, _ in result] == ["Pyhäjärvi", "Näsijärvi"]
    assert result[0][1] < result[1][1]


def test_search_prefers_prefix_then_area() -> None:
    """Prefix matches first, the biggest lake first among them."""
    result = search_lakes(LAKES, "pyhä", 10)
    assert [lake.municipality for lake in result] == ["Säkylä", "Tampere"]


def test_search_by_municipality() -> None:
    """A municipality name finds its lakes."""
    result = search_lakes(LAKES, "Tampere", 10)
    assert {lake.name for lake in result} == {"Pyhäjärvi", "Näsijärvi"}


def test_search_empty_query() -> None:
    """Blank query finds nothing."""
    assert search_lakes(LAKES, "  ", 10) == []


RIIHIMAKI = [
    Lake("Vähäjärvi", "Riihimäki", 60.70, 24.70, 12.9, None, None),
    Lake("Vähäjärvi", "Riihimäki", 60.72, 24.72, 12.6, None, None),
    Lake("6738953 2542275", "Riihimäki", 60.71, 24.71, 1.2, None, None),
    Lake("Hirvijärvi", "Riihimäki", 60.66637, 24.63145, 430.4, 29.6, 12.9),
] + [
    Lake(f"Lampi {i}", "Riihimäki", 60.70 + i * 0.001, 24.70, 1.0, None, None)
    for i in range(20)
]


def test_unnamed_and_duplicate_names() -> None:
    """Coordinate names are unnamed ponds; same-name lakes get distinct keys."""
    assert RIIHIMAKI[2].unnamed and RIIHIMAKI[2].label.startswith("Nimetön lampi")
    assert RIIHIMAKI[0].key != RIIHIMAKI[1].key


def test_nearest_skips_unnamed_and_keeps_big_lakes() -> None:
    """Ponds do not crowd out a big lake; unnamed ponds are left out."""
    result = nearest_lakes(RIIHIMAKI, 60.70, 24.70, 10)
    names = [lake.name for lake, _ in result]
    assert "6738953 2542275" not in names
    assert "Hirvijärvi" in names
    assert len(result) == 11


def test_shore_distance() -> None:
    """Shore distance subtracts the lake radius."""
    big = RIIHIMAKI[3]
    centre = haversine_km(60.70, 24.70, big.latitude, big.longitude)
    assert 1.0 < centre - shore_km(big, 60.70, 24.70) < 1.3


def test_search_municipality_biggest_first() -> None:
    """Searching a municipality lists its biggest lake first, no unnamed ponds."""
    result = search_lakes(RIIHIMAKI, "riihimäki", 5)
    assert result[0].name == "Hirvijärvi"
    assert all(not lake.unnamed for lake in result)
