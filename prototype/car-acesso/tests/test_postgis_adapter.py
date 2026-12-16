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


def test_postgis_roundtrip_when_service_is_configured(monkeypatch):
    import os
    dsn = os.getenv("CAR_ACESSO_POSTGRES_DSN")
    if not dsn:
        pytest.skip("PostgreSQL/PostGIS de integração não configurado.")
    from app.postgis import initialize, replace_dataset, query_features
    from shapely import to_wkb
    from shapely.geometry import Point

    dataset_id = "ci_postgis_roundtrip"
    initialize(dsn)
    metadata = {"dataset_id": dataset_id, "source_name": "fixture sintética", "srs_id": 4326, "geometry_column": "geom", "columns": [{"name": "cod_imovel", "type": "VARCHAR"}, {"name": "municipio", "type": "VARCHAR"}]}
    try:
        count = replace_dataset(
            metadata,
            [[({"cod_imovel": "TESTE-001", "municipio": "Campinas"}, to_wkb(Point(-47.0, -22.9)), 4326)]],
            dsn,
        )
        assert count == 1
        result = query_features(
            dataset_id, filters={"municipio": "Campinas"},
            bbox=(-47.1, -23.0, -46.9, -22.8), srid=4326, dsn=dsn,
        )
        assert result["total"] == 1
        assert result["records"][0]["properties"]["cod_imovel"] == "TESTE-001"
        assert result["records"][0]["geometry"]["type"] == "Point"

        # Valida também as rotas HTTP reais que expõem o adaptador PostGIS.
        from fastapi.testclient import TestClient
        from app.main import app
        client = TestClient(app)
        assert client.get("/api/v1/postgis/health").status_code == 200
        catalog = client.get("/api/v1/postgis/catalog")
        assert catalog.status_code == 200
        assert any(item["dataset_id"] == dataset_id for item in catalog.json()["datasets"])
        api_result = client.post("/api/v1/postgis/query", json={
            "dataset_id": dataset_id,
            "filters": {"municipio": "Campinas"},
            "fields": ["cod_imovel"],
            "bbox": [-47.1, -23.0, -46.9, -22.8],
            "limit": 10,
        })
        assert api_result.status_code == 200, api_result.text
        assert api_result.json()["total"] == 1
        assert api_result.json()["records"][0]["cod_imovel"] == "TESTE-001"
        assert "geometry" not in api_result.json()["records"][0]

        geojson_result = client.post("/api/v1/postgis/geojson", json={
            "dataset_id": dataset_id,
            "filters": {"municipio": "Campinas"},
            "fields": ["cod_imovel"],
            "bbox": [-47.1, -23.0, -46.9, -22.8],
            "limit": 10,
        })
        assert geojson_result.status_code == 200, geojson_result.text
        assert geojson_result.json()["type"] == "FeatureCollection"
        assert geojson_result.json()["features"][0]["properties"]["cod_imovel"] == "TESTE-001"
        assert geojson_result.json()["features"][0]["geometry"]["type"] == "Point"

        related = client.get("/api/v1/postgis/related/TESTE-001")
        assert related.status_code == 200, related.text
        assert related.json()["datasets_found"] == 1
        assert related.json()["matches"][0]["records"][0]["municipio"] == "Campinas"

        exported = client.post("/api/v1/postgis/export.csv", json={
            "dataset_id": dataset_id,
            "filters": {"municipio": "Campinas"},
            "fields": ["cod_imovel", "municipio"],
            "limit": 10,
        })
        assert exported.status_code == 200, exported.text
        assert "cod_imovel,municipio" in exported.text
        assert "TESTE-001,Campinas" in exported.text

        empty_export = client.post("/api/v1/postgis/export.csv", json={
            "dataset_id": dataset_id,
            "filters": {"municipio": "Cidade inexistente"},
            "fields": ["cod_imovel", "municipio"],
        })
        assert empty_export.status_code == 200
        assert "cod_imovel,municipio" in empty_export.text
        assert "TESTE-001" not in empty_export.text

        monkeypatch.setenv("CAR_ACESSO_BACKEND", "postgis")
        get_export = client.get("/api/v1/export.csv", params={
            "dataset_id": dataset_id,
            "municipio": "Campinas",
        })
        assert get_export.status_code == 200
        assert "TESTE-001" in get_export.text

        home_resp = client.get("/")
        assert home_resp.status_code == 200
        assert "CAR Acesso" in home_resp.text
    finally:
        from app.postgis import connect
        with connect(dsn) as conn:
            conn.execute("DELETE FROM car_datasets WHERE dataset_id = %s", (dataset_id,))



def test_query_app_theme_index_aggregates_by_car_code_without_geometry(monkeypatch):
    from app import postgis

    calls = []

    class FakeCursor:
        def fetchall(self):
            return [
                (3, 2, "CAR-1", "Campinas", 2, ["APP de rios", "APP de nascentes"]),
                (3, 2, "CAR-2", "Campinas", 1, ["APP de rios"]),
            ]

    class FakeConnection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, sql, params):
            calls.append((sql, params))
            return FakeCursor()

    monkeypatch.setattr(postgis, "connect", lambda dsn=None: FakeConnection())
    result = postgis.query_app_theme_index("app_dataset", "Campinas", max_codes=100)

    assert result["total_rows"] == 3
    assert result["distinct_codes"] == 2
    assert result["complete"] is True
    assert result["profiles"][0]["feature_count"] == 2
    assert result["profiles"][0]["themes"] == ["APP de rios", "APP de nascentes"]
    assert calls[0][1] == ("app_dataset", "Campinas", 101)
    assert "ST_AsGeoJSON" not in calls[0][0]
