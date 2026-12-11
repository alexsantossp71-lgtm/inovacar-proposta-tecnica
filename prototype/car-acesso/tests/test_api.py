from pathlib import Path
import os
import sqlite3
import struct

from shapely import from_wkb, to_wkb
from shapely.geometry import Polygon

from fastapi.testclient import TestClient

from app import db
from app.ingest import ingest_csv, ingest_gpkg
from app.main import app


def test_query_and_export(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.duckdb")
    csv_file = tmp_path / "amostra.csv"
    csv_file.write_text(
        "codigo_imovel,uf,municipio,situacao,area_ha\n"
        "CAR-001,SP,Campinas,AT,12.5\n"
        "CAR-002,MG,Uberlandia,PE,20.0\n"
        "CAR-003,SP,Santos,AT,8.0\n",
        encoding="utf-8",
    )
    metadata = ingest_csv(csv_file, source_name="Amostra sintética", source_license="Dados fictícios")
    client = TestClient(app)
    response = client.post("/api/v1/query", json={
        "dataset_id": metadata["dataset_id"],
        "filters": {"uf": "SP", "situacao": "AT"},
        "fields": ["codigo_imovel", "municipio", "area_ha"],
        "limit": 10,
        "offset": 0,
    })
    assert response.status_code == 200
    assert response.json()["total"] == 2

    filtered_export = client.post("/api/v1/export.csv", json={
        "dataset_id": metadata["dataset_id"],
        "filters": {"uf": "SP"},
        "fields": ["codigo_imovel", "municipio"],
    })
    assert filtered_export.status_code == 200
    assert "CAR-001,Campinas" in filtered_export.text
    assert "CAR-002" not in filtered_export.text


def test_reject_unknown_filter(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "unknown.duckdb")
    csv_file = tmp_path / "amostra.csv"
    csv_file.write_text("codigo_imovel,uf\nCAR-001,SP\n", encoding="utf-8")
    ingest_csv(csv_file)
    response = TestClient(app).post("/api/v1/query", json={"filters": {"cpf": "123"}})
    assert response.status_code == 422


def test_stream_export_reads_multiple_batches(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "batch.duckdb")
    csv_file = tmp_path / "lote.csv"
    rows = ["codigo_imovel,uf"] + [f"CAR-{index:04d},SP" for index in range(2001)]
    csv_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    metadata = ingest_csv(csv_file)
    response = TestClient(app).post("/api/v1/export.csv", json={
        "dataset_id": metadata["dataset_id"],
        "filters": {"uf": "SP"},
        "fields": ["codigo_imovel"],
    })
    assert response.status_code == 200
    exported_rows = response.text.splitlines()
    assert len(exported_rows) == 2002
    assert exported_rows[1] == "CAR-0000"
    assert exported_rows[-1] == "CAR-2000"


def test_brazilian_semicolon_csv_and_multiple_datasets(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "br.duckdb")
    first = tmp_path / "SP_Campinas_APP.csv"
    first.write_text(
        "\ufeffcod_imovel;cod_estado;municipio;num_area\n"
        "SP-001;SP;Campinas;12,75\n"
        "SP-002;SP;Campinas;3,50\n",
        encoding="utf-8",
    )
    second = tmp_path / "SP_Campinas_RESERVA_LEGAL.csv"
    second.write_text(
        "cod_imovel;cod_estado;municipio;num_area\n"
        "SP-001;SP;Campinas;1,25\n",
        encoding="utf-8",
    )
    app_meta = ingest_csv(first)
    rl_meta = ingest_csv(second)
    catalog = TestClient(app).get("/api/v1/catalog").json()["datasets"]
    assert len(catalog) == 2
    assert app_meta["row_count"] == 2
    assert rl_meta["row_count"] == 1
    result = TestClient(app).post("/api/v1/query", json={
        "dataset_id": app_meta["dataset_id"],
        "fields": ["cod_imovel", "num_area"],
    }).json()
    assert result["total"] == 2
    assert result["records"][0]["num_area"] == 12.75


def test_gpkg_import_preserves_geometry_blob_and_bbox_filter(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "spatial.duckdb")
    gpkg = tmp_path / "campinas.gpkg"
    with sqlite3.connect(gpkg) as con:
        con.execute("CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT, identifier TEXT, description TEXT DEFAULT '', last_change TEXT DEFAULT '', min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER)")
        con.execute("CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER, z TINYINT, m TINYINT)")
        con.execute("CREATE TABLE APP (fid INTEGER PRIMARY KEY, cod_imovel TEXT, the_geom BLOB, num_area REAL)")
        con.execute("INSERT INTO gpkg_contents(table_name,data_type,identifier,srs_id) VALUES ('APP','features','APP',4326)")
        con.execute("INSERT INTO gpkg_geometry_columns VALUES ('APP','the_geom','MULTIPOLYGON',4326,0,0)")
        geometry = bytes([71, 80, 0, 3]) + struct.pack("<i4d", 4326, 10.0, 11.0, 20.0, 21.0) + to_wkb(Polygon([(10,20),(11,20),(11,20.2),(10.2,20.2),(10.2,21),(10,21),(10,20)]))
        con.execute("INSERT INTO APP VALUES (1,'SP-001',?,12.5)", (geometry,))
    imported = ingest_gpkg(gpkg)
    assert len(imported) == 1
    assert imported[0]["row_count"] == 1
    assert imported[0]["layer"]["geometry_type"] == "MULTIPOLYGON"
    with db.connect() as con:
        row = con.execute('SELECT cod_imovel, the_geom FROM "car_campinas_app"').fetchone()
    assert row[0] == "SP-001"
    assert bytes(row[1]) == geometry

    client = TestClient(app)
    spatial = client.post("/api/v1/query", json={
        "dataset_id": imported[0]["dataset_id"],
        "fields": ["cod_imovel"],
        "bbox": [10.05, 20.05, 10.15, 20.15],
    })
    assert spatial.status_code == 200
    assert spatial.json()["total"] == 1
    outside = client.post("/api/v1/query", json={
        "dataset_id": imported[0]["dataset_id"],
        "fields": ["cod_imovel"],
        "bbox": [10.8, 20.8, 10.9, 20.9],
    })
    assert outside.status_code == 200
    assert outside.json()["total"] == 0

    geojson = client.post("/api/v1/geojson", json={
        "dataset_id": imported[0]["dataset_id"],
        "bbox": [10.05, 20.05, 10.15, 20.15],
        "fields": ["cod_imovel", "num_area"],
    })
    assert geojson.status_code == 200
    assert geojson.json()["type"] == "FeatureCollection"
    assert len(geojson.json()["features"]) == 1
    assert geojson.json()["features"][0]["properties"]["cod_imovel"] == "SP-001"

    spatial_export = client.post("/api/v1/export.csv", json={
        "dataset_id": imported[0]["dataset_id"],
        "fields": ["cod_imovel", "num_area"],
        "bbox": [10.05, 20.05, 10.15, 20.15],
    })
    assert spatial_export.status_code == 200
    assert "SP-001" in spatial_export.text

    binary_export = client.post("/api/v1/export.csv", json={
        "dataset_id": imported[0]["dataset_id"],
        "fields": [geometry_column],
    })
    assert binary_export.status_code == 422


def test_related_lookup_across_datasets(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "related.duckdb")
    app_csv = tmp_path / "APP.csv"
    rl_csv = tmp_path / "RESERVA_LEGAL.csv"
    app_csv.write_text("cod_imovel;municipio\nSP-123;Campinas\n", encoding="utf-8")
    rl_csv.write_text("cod_imovel;municipio\nSP-123;Campinas\n", encoding="utf-8")
    ingest_csv(app_csv)
    ingest_csv(rl_csv)
    response = TestClient(app).get("/api/v1/related/SP-123")
    assert response.status_code == 200
    payload = response.json()
    assert payload["datasets_found"] == 2
    assert all(item["records"][0]["cod_imovel"] == "SP-123" for item in payload["matches"])


def test_published_campinas_app_geopackage_when_provided(tmp_path: Path, monkeypatch):
    source = os.getenv("CAR_ACESSO_REAL_GPKG")
    if not source:
        import pytest
        pytest.skip("GeoPackage oficial é baixado apenas no job de integração.")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "real-car.duckdb")
    imported = ingest_gpkg(source, source_version="dados-car-campinas-v1")
    app_layers = [item for item in imported if item["layer"]["table_name"].upper() == "APP"]
    assert app_layers, "Camada APP não encontrada no GeoPackage publicado."
    app_layer = app_layers[0]
    assert app_layer["row_count"] > 0
    names = {column["name"] for column in app_layer["columns"]}
    assert "cod_imovel" in names
    geometry_column = app_layer["layer"]["geometry_column"]
    assert geometry_column in names
    with db.connect() as con:
        stored = con.execute(f'SELECT COUNT(*) FROM "{app_layer["table_name"]}"').fetchone()[0]
        non_null_geometry = con.execute(
            f'SELECT COUNT(*) FROM "{app_layer["table_name"]}" WHERE "{geometry_column}" IS NOT NULL'
        ).fetchone()[0]
    assert stored == app_layer["row_count"]
    assert non_null_geometry > 0

    # Confere se o envelope extraído do cabeçalho GeoPackage corresponde ao WKB real.
    with db.connect() as con:
        samples = con.execute(
            f'SELECT "{geometry_column}", "__bbox_min_x", "__bbox_min_y", "__bbox_max_x", "__bbox_max_y" '
            f'FROM "{app_layer["table_name"]}" WHERE "{geometry_column}" IS NOT NULL LIMIT 20'
        ).fetchall()
    envelope_sizes = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}
    for blob, min_x, min_y, max_x, max_y in samples:
        if min_x is None:
            continue
        raw = bytes(blob)
        envelope_code = (raw[3] >> 1) & 0x07
        wkb_offset = 8 + envelope_sizes[envelope_code] * 8
        actual_bounds = from_wkb(raw[wkb_offset:]).bounds
        stored_bounds = (min_x, min_y, max_x, max_y)
        assert all(abs(a - b) < 1e-6 for a, b in zip(actual_bounds, stored_bounds))

    api_result = TestClient(app).post("/api/v1/query", json={
        "dataset_id": app_layer["dataset_id"],
        "limit": 5,
    })
    assert api_result.status_code == 200
    assert len(api_result.json()["records"]) == 5
    assert geometry_column not in api_result.json()["fields"]

    # Integração completa: importa todos os CSVs e GeoPackages entregues no repositório.
    data_root = Path(__file__).parents[1] / "data" / "originais"
    csv_files = sorted((data_root / "csv").glob("*.csv"))
    gpkg_files = sorted((data_root / "cpkg").glob("*.gpkg"))
    assert csv_files, "Nenhum CSV real de Campinas encontrado no checkout."
    assert gpkg_files, "Nenhum GeoPackage real de Campinas encontrado no checkout."
    imported_csv = [ingest_csv(item, source_version="Campinas / pacote versionado") for item in csv_files]
    imported_gpkg = []
    for item in gpkg_files:
        imported_gpkg.extend(ingest_gpkg(item, source_version="Campinas / pacote versionado"))
    assert all(item["row_count"] > 0 for item in imported_csv)
    assert all(item["row_count"] > 0 for item in imported_gpkg)
    all_ids = [item["dataset_id"] for item in imported_csv + imported_gpkg]
    assert len(all_ids) == len(set(all_ids)), "IDs de conjuntos duplicados no pacote de Campinas."
    assert len(imported_csv) >= 8
    assert len(imported_gpkg) >= 7
