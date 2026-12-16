"""Tests for the lake helpers."""

from custom_components.kalavahti.api import haversine_km, nearest_lakes, search_lakes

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
