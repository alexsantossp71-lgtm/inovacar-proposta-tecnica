from __future__ import annotations

import os
import sqlite3
import struct
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from shapely import to_wkb
from shapely.geometry import Polygon

from app import db
from app.ingest import ingest_csv, ingest_gpkg
from app.main import app
from app.migrate_postgis import run_migration, verify_migration
from app.postgis import connect, initialize


def _require_dsn() -> str:
    dsn = os.getenv("CAR_ACESSO_POSTGRES_DSN")
    if not dsn:
        pytest.skip("PostgreSQL/PostGIS de integração não configurado (CAR_ACESSO_POSTGRES_DSN).")
    return dsn


def test_full_integrity_catalog_spatial_related_csv_and_unified_routes(tmp_path: Path, monkeypatch):
    dsn = _require_dsn()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "integrity.duckdb")

    csv_path = tmp_path / "itest_imoveis.csv"
    csv_path.write_text(
        "\ufeffcod_imovel;municipio;cod_estado;num_area;observacao\n"
        "SP-INT-001;Campinas;SP;14,25;Área com acentuação çãõ\n"
        "SP-INT-002;Campinas;SP;3,50;\n",
        encoding="utf-8",
    )
    csv_meta = ingest_csv(csv_path, source_name="Fonte Teste", source_version="v-itest")

    gpkg_path = tmp_path / "itest_app.gpkg"
    with sqlite3.connect(gpkg_path) as con:
        con.execute("CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT, identifier TEXT, description TEXT DEFAULT '', last_change TEXT DEFAULT '', min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER)")
        con.execute("CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER, z TINYINT, m TINYINT)")
        con.execute("CREATE TABLE APP (fid INTEGER PRIMARY KEY, cod_imovel TEXT, municipio TEXT, the_geom BLOB, num_area REAL)")
        con.execute("INSERT INTO gpkg_contents(table_name,data_type,identifier,srs_id) VALUES ('APP','features','APP',4326)")
        con.execute("INSERT INTO gpkg_geometry_columns VALUES ('APP','the_geom','MULTIPOLYGON',4326,0,0)")
        poly1 = Polygon([(-47.06, -22.91), (-47.05, -22.91), (-47.05, -22.90), (-47.06, -22.90), (-47.06, -22.91)])
        poly2 = Polygon([(-47.20, -23.10), (-47.19, -23.10), (-47.19, -23.09), (-47.20, -23.09), (-47.20, -23.10)])
        blob1 = bytes([71, 80, 0, 3]) + struct.pack("<i4d", 4326, -47.06, -47.05, -22.91, -22.90) + to_wkb(poly1)
        blob2 = bytes([71, 80, 0, 3]) + struct.pack("<i4d", 4326, -47.20, -47.19, -23.10, -23.09) + to_wkb(poly2)
        con.execute("INSERT INTO APP VALUES (1, 'SP-INT-001', 'Campinas', ?, 2.5)", (blob1,))
        con.execute("INSERT INTO APP VALUES (2, 'SP-INT-002', 'Campinas', ?, 1.0)", (blob2,))

    gpkg_metas = ingest_gpkg(gpkg_path, source_name="Fonte Teste", source_version="v-itest")
    gpkg_ds_id = gpkg_metas[0]["dataset_id"]
    csv_ds_id = csv_meta["dataset_id"]
    state_file = tmp_path / "integrity_state.json"

    initialize(dsn)
    try:
        res = run_migration(
            project_root=tmp_path,
            dsn=dsn,
            batch_size=1,
            method="copy",
            migration_id="mig-integrity-test",
            state_path=state_file,
            prepare=False,
            verify=True,
        )
        assert res["status"] == "Concluída"
        ver = verify_migration(dsn=dsn, include_manifest_check=False)
        assert ver["passed"] is True
        assert ver["datasets_checked"] == 2

        gpkg_ver = next(d for d in ver["datasets"] if d["dataset_id"] == gpkg_ds_id)
        assert gpkg_ver["imported_rows"] == 2
        assert gpkg_ver["geom_non_null"] == 2
        assert gpkg_ver["geom_null"] == 0
        assert gpkg_ver["geom_invalid"] == 0
        assert gpkg_ver["geom_srid_range"] == [4326, 4326]
        assert gpkg_ver["gist_index_present"] is True
        assert gpkg_ver["spatial_query_count"] >= 1

        # Testa também a unificação das rotas principais /api/v1/* no modo PostGIS
        monkeypatch.setenv("CAR_ACESSO_BACKEND", "postgis")
        client = TestClient(app)

        assert client.get("/api/v1/health").json()["backend"] == "postgis"
        cat = client.get("/api/v1/catalog").json()["datasets"]
        cat_ids = {item["dataset_id"] for item in cat}
        assert {csv_ds_id, gpkg_ds_id}.issubset(cat_ids)

        q = client.post("/api/v1/query", json={
            "dataset_id": csv_ds_id,
            "filters": {"cod_imovel": "SP-INT-001"},
            "fields": ["cod_imovel", "num_area", "observacao"],
        })
        assert q.status_code == 200
        assert q.json()["total"] == 1
        assert q.json()["records"][0]["observacao"] == "Área com acentuação çãõ"

        null_q = client.post("/api/v1/query", json={
            "dataset_id": csv_ds_id,
            "filters": {"observacao": None},
            "fields": ["cod_imovel"],
        })
        assert null_q.status_code == 200
        assert null_q.json()["total"] == 1
        assert null_q.json()["records"][0]["cod_imovel"] == "SP-INT-002"

        gj = client.post("/api/v1/geojson", json={
            "dataset_id": gpkg_ds_id,
            "bbox": [-47.07, -22.92, -47.04, -22.89],
            "fields": ["cod_imovel"],
        })
        assert gj.status_code == 200
        assert gj.json()["total"] == 1
        assert gj.json()["features"][0]["properties"]["cod_imovel"] == "SP-INT-001"

        rel = client.get("/api/v1/related/SP-INT-001")
        assert rel.status_code == 200
        assert rel.json()["datasets_found"] >= 2

        exp = client.post("/api/v1/export.csv", json={
            "dataset_id": csv_ds_id,
            "filters": {"municipio": "Campinas"},
            "fields": ["cod_imovel", "num_area"],
        })
        assert exp.status_code == 200
        assert "SP-INT-001,14.25" in exp.text
    finally:
        with connect(dsn) as conn:
            conn.execute("DELETE FROM car_datasets WHERE dataset_id = ANY(%s)", ([csv_ds_id, gpkg_ds_id],))
            conn.execute("DELETE FROM car_features_staging WHERE migration_id = %s", ("mig-integrity-test",))
            conn.execute("DELETE FROM car_migration_checkpoints WHERE migration_id = %s", ("mig-integrity-test",))

