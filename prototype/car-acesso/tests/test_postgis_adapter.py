from __future__ import annotations

import struct

import pytest
from shapely import from_wkb, to_wkb
from shapely.geometry import Point

from app.postgis import _gpkg_wkb, query_features


def _gpkg_point(x: float, y: float) -> bytes:
    return bytes([71, 80, 0, 1]) + struct.pack("<i", 4326) + to_wkb(Point(x, y))


def test_gpkg_binary_is_converted_to_wkb():
    geometry = from_wkb(_gpkg_wkb(_gpkg_point(-47.0, -22.9)))
    assert geometry.x == pytest.approx(-47.0)
    assert geometry.y == pytest.approx(-22.9)


def test_invalid_gpkg_header_returns_none():
    assert _gpkg_wkb(b"not-a-gpkg") is None


def test_query_rejects_unsafe_pagination_before_database_connection():
    with pytest.raises(ValueError, match="Paginação"):
        query_features("dataset", limit=501)
    with pytest.raises(ValueError, match="20 filtros"):
        query_features("dataset", filters={f"field_{i}": "x" for i in range(21)})
    with pytest.raises(ValueError, match="BBox/SRID"):
        query_features("dataset", bbox=(1, 1, 0, 0), srid=4326)
