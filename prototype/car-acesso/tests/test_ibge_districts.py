from __future__ import annotations

import hashlib
import io
import sqlite3
import struct
from urllib.error import URLError
from pathlib import Path

import pytest
from fastapi import HTTPException
from shapely import to_wkb
from shapely.geometry import Polygon

from app import ibge_districts_api as api
from app import import_ibge_districts as importer
from app.compare_district_boundaries import compare_district_boundaries
from app.import_ibge_districts import (
    SOURCE_NAME,
    TARGET_DISTRICTS,
    normalize_district_code,
    validate_ibge_district_gpkg,
)


def _gpkg(path: Path, *, omit_codes: set[str] | None = None) -> Path:
    omit_codes = omit_codes or set()
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE gpkg_contents (
            table_name TEXT, data_type TEXT, identifier TEXT, srs_id INTEGER
        );
        CREATE TABLE gpkg_geometry_columns (
            table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER
        );
        CREATE TABLE districts (
            fid INTEGER PRIMARY KEY,
            CD_MUN TEXT,
            NM_MUN TEXT,
            CD_DIST TEXT,
            NM_DIST TEXT,
            geom BLOB
        );
        INSERT INTO gpkg_contents VALUES ('districts', 'features', 'districts', 4674);
        INSERT INTO gpkg_geometry_columns VALUES ('districts', 'geom', 'MULTIPOLYGON', 4674);
    """)
    rows = [
        ("05", "Campinas"),
        ("10", "Barão Geraldo"),
        ("15", "Joaquim Egídio"),
        ("20", "Nova Aparecida"),
        ("25", "Souzas"),
        ("30", "Ouro Verde"),
        ("35", "Campo Grande"),
    ]
    for index, (code, name) in enumerate(rows, start=1):
        if code not in omit_codes:
            con.execute(
                "INSERT INTO districts VALUES (?, ?, ?, ?, ?, ?)",
                (index, "3509502", "Campinas", code, name, b"fake-geometry"),
            )
    con.commit()
    con.close()
    return path


def test_district_code_normalization_accepts_short_and_full_ibge_codes():
    assert normalize_district_code("05") == "05"
    assert normalize_district_code("350950205") == "05"
    assert normalize_district_code("10") == "10"
    assert normalize_district_code("350950210") == "10"
    assert normalize_district_code("350950215") == "15"
    assert normalize_district_code("350950220") == "20"
    assert normalize_district_code("350950225") == "25"
    assert normalize_district_code("350950230") == "30"
    assert normalize_district_code("350950235") == "35"
    assert normalize_district_code("invalid") is None


def test_validate_ibge_district_gpkg_finds_only_target_campinas_layer(tmp_path):
    path = _gpkg(tmp_path / "districts.gpkg")
    result = validate_ibge_district_gpkg(path)

    assert result["layer"] == "districts"
    assert result["municipality_code"] == "3509502"
    assert {item["district_code"] for item in result["districts"]} == {"05", "10", "15", "20", "25", "30", "35"}
    assert result["validation_status"] == "schema_and_target_codes_verified"
    assert result["administrative_status"] == "reference_only_2022_not_current_law_validation"


def test_validate_ibge_district_gpkg_fails_when_a_target_district_is_absent(tmp_path):
    path = _gpkg(tmp_path / "districts.gpkg", omit_codes={"15"})
    with pytest.raises(ValueError, match="não contém todos os distritos-alvo"):
        validate_ibge_district_gpkg(path)


def test_district_endpoint_returns_only_requested_campinas_reference_polygons(monkeypatch):
    metadata = {
        "dataset_id": "sp_distritos_cd2022_districts",
        "source_name": SOURCE_NAME,
        "source_url": "https://geoftp.ibge.gov.br/example.gpkg",
        "source_version": "2022",
        "captured_at": "2026-12-15",
        "srs_id": 4674,
        "geometry_column": "geom",
        "source_version": "Censo Demográfico 2022 · malha distrital por UF · SP",
        "columns": [
            {"name": "CD_MUN"}, {"name": "CD_DIST"}, {"name": "NM_DIST"}, {"name": "geom", "type": "BLOB"}
        ],
    }
    monkeypatch.setattr(api, "postgis_catalog", lambda: [metadata])
    monkeypatch.setattr(api, "query_features", lambda *args, **kwargs: {
        "total": 7,
        "records": [
            {"properties": {"CD_MUN": "3509502", "CD_DIST": "05", "NM_DIST": "Campinas"},
             "geometry": {"type": "Polygon", "coordinates": [[[-1, 0], [0, 0], [0, 1], [-1, 0]]]}},
            {"properties": {"CD_MUN": "3509502", "CD_DIST": "10", "NM_DIST": "Barão Geraldo"},
             "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}},
            {"properties": {"CD_MUN": "3509502", "CD_DIST": "15", "NM_DIST": "Joaquim Egídio"},
             "geometry": {"type": "Polygon", "coordinates": [[[1, 0], [2, 0], [2, 1], [1, 0]]]}},
            {"properties": {"CD_MUN": "3509502", "CD_DIST": "20", "NM_DIST": "Nova Aparecida"},
             "geometry": {"type": "Polygon", "coordinates": [[[2, 0], [3, 0], [3, 1], [2, 0]]]}},
            {"properties": {"CD_MUN": "3509502", "CD_DIST": "25", "NM_DIST": "Souzas"},
             "geometry": {"type": "Polygon", "coordinates": [[[3, 0], [4, 0], [4, 1], [3, 0]]]}},
            {"properties": {"CD_MUN": "3509502", "CD_DIST": "30", "NM_DIST": "Ouro Verde"},
             "geometry": {"type": "Polygon", "coordinates": [[[4, 0], [5, 0], [5, 1], [4, 0]]]}},
            {"properties": {"CD_MUN": "3509502", "CD_DIST": "35", "NM_DIST": "Campo Grande"},
             "geometry": {"type": "Polygon", "coordinates": [[[5, 0], [6, 0], [6, 1], [5, 0]]]}},
        ],
    })
    result = api.campinas_ibge_districts()

    assert len(result["features"]) == 7
    assert result["coverage"]["complete_for_requested_districts"] is True
    assert result["coverage"]["usable_as_property_search_filter"] is False
    sousas = next(item for item in result["features"] if item["properties"]["district_code"] == "25")
    assert sousas["properties"]["district_name"] == "Sousas"
    assert sousas["properties"]["source_district_names"] == ["Souzas"]
    assert sousas["properties"]["validated_for_current_municipal_law"] is False


def test_district_endpoint_explains_when_geopackage_has_not_been_migrated(monkeypatch):
    monkeypatch.setattr(api, "postgis_catalog", lambda: [])
    with pytest.raises(HTTPException) as exc:
        api.campinas_ibge_districts()
    assert exc.value.status_code == 404

def test_downloader_uses_official_ftp_mirror_and_reports_actual_source(tmp_path, monkeypatch):
    payload = b"GeoPackage test payload" + (b"x" * 1_000_100)
    attempted_urls = []

    class Response(io.BytesIO):
        def __init__(self, data: bytes):
            super().__init__(data)
            self.headers = {"Content-Length": str(len(data))}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    def fake_urlopen(request, timeout):
        attempted_urls.append(request.full_url)
        if len(attempted_urls) == 1:
            raise URLError("GeoFTP indisponível")
        return Response(payload)

    monkeypatch.setattr(importer, "urlopen", fake_urlopen)
    def fake_validate(path):
        assert Path(path).suffix == ".gpkg"
        return {"file": str(path), "layer": "districts", "srid": 4674}

    monkeypatch.setattr(importer, "validate_ibge_district_gpkg", fake_validate)

    target = tmp_path / "SP_distritos_CD2022.gpkg"
    result = importer.download_ibge_district_gpkg(target)

    assert attempted_urls == list(importer.SOURCE_URLS[:2])
    assert result["downloaded"] is True
    assert result["download_url"] == importer.SOURCE_URL_FALLBACKS[0]
    assert target.read_bytes() == payload

def test_downloader_uses_pinned_github_release_asset_as_last_resort(tmp_path, monkeypatch):
    payload = b"Verified IBGE release fixture" + (b"z" * 1_000_100)
    expected_sha256 = hashlib.sha256(payload).hexdigest()
    attempted_urls = []

    class Response(io.BytesIO):
        def __init__(self, data: bytes):
            super().__init__(data)
            self.headers = {"Content-Length": str(len(data))}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    def fake_urlopen(request, timeout):
        attempted_urls.append(request.full_url)
        if request.full_url != importer.SOURCE_URL_GITHUB_RELEASE:
            raise URLError("Fonte oficial indisponível")
        return Response(payload)

    def fake_validate(path):
        assert Path(path).suffix == ".gpkg"
        return {"file": str(path), "layer": "districts", "srid": 4674}

    monkeypatch.setattr(importer, "urlopen", fake_urlopen)
    monkeypatch.setattr(importer, "validate_ibge_district_gpkg", fake_validate)
    monkeypatch.setattr(importer, "SOURCE_URL_GITHUB_RELEASE_SHA256", expected_sha256)

    target = tmp_path / "SP_distritos_CD2022.gpkg"
    result = importer.download_ibge_district_gpkg(target)

    assert attempted_urls == list(importer.SOURCE_URLS)
    assert result["download_url"] == importer.SOURCE_URL_GITHUB_RELEASE
    assert result["sha256"] == expected_sha256
    assert target.read_bytes() == payload

def _district_gpkg(path: Path, *, shift: float = 0.0) -> Path:
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE gpkg_contents (
            table_name TEXT, data_type TEXT, identifier TEXT, srs_id INTEGER
        );
        CREATE TABLE gpkg_geometry_columns (
            table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER
        );
        CREATE TABLE districts (
            fid INTEGER PRIMARY KEY,
            CD_MUN TEXT,
            CD_DIST TEXT,
            NM_DIST TEXT,
            geom BLOB
        );
        INSERT INTO gpkg_contents VALUES ('districts', 'features', 'districts', 4674);
        INSERT INTO gpkg_geometry_columns VALUES ('districts', 'geom', 'POLYGON', 4674);
    """)
    for index, (code, name) in enumerate([
        ("10", "Barão Geraldo"),
        ("15", "Joaquim Egídio"),
        ("20", "Nova Aparecida"),
        ("25", "Souzas"),
        ("30", "Ouro Verde"),
        ("35", "Campo Grande"),
    ]):
        x = -47.1 + index * 0.01 + shift
        y = -22.8
        polygon = Polygon([
            (x, y), (x + 0.005, y),
            (x + 0.005, y + 0.005), (x, y + 0.005), (x, y),
        ])
        min_x, min_y, max_x, max_y = polygon.bounds
        header = (
            b"GP"
            + bytes([0, 0x03])
            + struct.pack("<i", 4674)
            + struct.pack("<4d", min_x, max_x, min_y, max_y)
        )
        geom = header + to_wkb(polygon, byte_order=1)
        con.execute(
            "INSERT INTO districts VALUES (?, ?, ?, ?, ?)",
            (index + 1, "3509502", code, name, geom),
        )
    con.commit()
    con.close()
    return path


def test_compare_district_boundaries_reports_metrics_without_approving_filter(tmp_path):
    ibge = _district_gpkg(tmp_path / "ibge.gpkg")
    municipal = _district_gpkg(tmp_path / "municipal.gpkg", shift=0.0001)

    report = compare_district_boundaries(
        ibge,
        municipal,
        municipal_layer="districts",
        municipal_code_field="CD_DIST",
        municipal_name_field="NM_DIST",
        ibge_layer="districts",
    )

    assert report["comparison_status"] == "metrics_only_pending_authority_and_legal_review"
    assert report["property_filter_approved"] is False
    assert report["metric_crs"] == "EPSG:31983"
    assert [item["district_code"] for item in report["districts"]] == ["10", "15", "20", "25", "30", "35"]
    assert all(item["intersection_over_union"] > 0 for item in report["districts"])
    assert all(item["intersection_over_union"] < 1 for item in report["districts"])
    assert all(item["symmetric_difference_ha"] > 0 for item in report["districts"])
    assert report["districts"][3]["ibge_source_names"] == ["Souzas"]
    assert report["districts"][3]["municipal_source_names"] == ["Souzas"]


def test_compare_district_boundaries_rejects_incomplete_municipal_reference(tmp_path):
    ibge = _district_gpkg(tmp_path / "ibge.gpkg")
    municipal = _district_gpkg(tmp_path / "municipal.gpkg")
    with sqlite3.connect(municipal) as con:
        con.execute("DELETE FROM districts WHERE CD_DIST = '15'")

    with pytest.raises(ValueError, match="sem os códigos distritais necessários"):
        compare_district_boundaries(
            ibge,
            municipal,
            municipal_layer="districts",
            municipal_code_field="CD_DIST",
            municipal_name_field="NM_DIST",
            ibge_layer="districts",
        )

def _district_gpkg_with_municipal_codes(path: Path, *, shift: float = 0.0) -> Path:
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE gpkg_contents (
            table_name TEXT, data_type TEXT, identifier TEXT, srs_id INTEGER
        );
        CREATE TABLE gpkg_geometry_columns (
            table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER
        );
        CREATE TABLE districts (
            fid INTEGER PRIMARY KEY,
            CR TEXT,
            DESCRICAO TEXT,
            geom BLOB
        );
        INSERT INTO gpkg_contents VALUES ('districts', 'features', 'districts', 4674);
        INSERT INTO gpkg_geometry_columns VALUES ('districts', 'geom', 'POLYGON', 4674);
    """)
    for index, (code, name) in enumerate([
        ("BG", "BARAO GERALDO"),
        ("JE", "JOAQUIM EGIDIO"),
        ("NA", "NOVA APARECIDA"),
        ("SO", "SOUSAS"),
        ("OV", "OURO VERDE"),
        ("CG", "CAMPO GRANDE"),
    ]):
        x = -47.1 + index * 0.01 + shift
        y = -22.8
        polygon = Polygon([
            (x, y), (x + 0.005, y),
            (x + 0.005, y + 0.005), (x, y + 0.005), (x, y),
        ])
        min_x, min_y, max_x, max_y = polygon.bounds
        header = (
            b"GP"
            + bytes([0, 0x03])
            + struct.pack("<i", 4674)
            + struct.pack("<4d", min_x, max_x, min_y, max_y)
        )
        geom = header + to_wkb(polygon, byte_order=1)
        con.execute(
            "INSERT INTO districts VALUES (?, ?, ?, ?)",
            (index + 1, code, name, geom),
        )
    con.commit()
    con.close()
    return path


def test_compare_district_boundaries_supports_explicit_municipal_code_mapping(tmp_path):
    ibge = _district_gpkg(tmp_path / "ibge.gpkg")
    municipal = _district_gpkg_with_municipal_codes(
        tmp_path / "municipal.gpkg",
        shift=0.0001,
    )

    report = compare_district_boundaries(
        ibge,
        municipal,
        municipal_layer="districts",
        municipal_code_field="CR",
        municipal_name_field="DESCRICAO",
        municipal_code_mapping={"BG": "10", "JE": "15", "NA": "20", "SO": "25", "OV": "30", "CG": "35"},
        ibge_layer="districts",
    )

    assert [item["district_code"] for item in report["districts"]] == ["10", "15", "20", "25", "30", "35"]
    assert report["municipal_reference_source"]["code_mapping"] == {
        "BG": "10", "JE": "15", "NA": "20", "SO": "25", "OV": "30", "CG": "35"
    }
    assert report["districts"][0]["municipal_source_names"] == ["BARAO GERALDO"]
    assert report["districts"][1]["municipal_source_names"] == ["JOAQUIM EGIDIO"]
    assert report["districts"][2]["municipal_source_names"] == ["NOVA APARECIDA"]
    assert report["districts"][3]["municipal_source_names"] == ["SOUSAS"]
    assert report["districts"][4]["municipal_source_names"] == ["OURO VERDE"]
    assert report["districts"][5]["municipal_source_names"] == ["CAMPO GRANDE"]

