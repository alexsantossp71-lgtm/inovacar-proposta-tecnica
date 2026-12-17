from __future__ import annotations

import zipfile
from pathlib import Path

from openpyxl import Workbook

from scripts.extrair_mapbiomas_campinas import EXPECTED_YEARS, ValidationError, extract


def _source_zip(path: Path, *, include_campinas: bool = True) -> None:
    workbook_path = path.with_suffix(".xlsx")
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "COVERAGE_11"
    headers = ["ID", "country", "biome", "region", "state", "geocode", "municipality",
               "municipality-state", "class", "class_level_0", "class_level_1", "class_level_2"]
    headers += EXPECTED_YEARS
    sheet.append(headers)
    if include_campinas:
        sheet.append([1, "Brasil", "Mata Atlântica", "Sudeste", "São Paulo", "3509502",
                      "Campinas", "Campinas - São Paulo", 3, "Natural", "1. Forest",
                      "1.1. Forest Formation", *([100.0] * len(EXPECTED_YEARS))])
    sheet.append([2, "Brasil", "Cerrado", "Centro-Oeste", "Goiás", "5208707",
                  "Goiânia", "Goiânia - Goiás", 3, "Natural", "1. Forest",
                  "1.1. Forest Formation", *([200.0] * len(EXPECTED_YEARS))])
    workbook.save(workbook_path)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(workbook_path, workbook_path.name)


def test_extracts_only_campinas_and_writes_provenance(tmp_path):
    source = tmp_path / "mapbiomas.zip"
    output = tmp_path / "campinas.csv"
    manifest_path = tmp_path / "campinas.json"
    _source_zip(source)

    manifest = extract(source, output, manifest_path)

    assert manifest["ibge_code"] == "3509502"
    assert manifest["rows"] == 1
    assert manifest["unit"] == "hectares"
    assert manifest["ingestion_status"] == "not_ingested"
    lines = output.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert ",Campinas," in lines[1]
    assert manifest_path.exists()


def test_rejects_missing_campinas_records(tmp_path):
    source = tmp_path / "mapbiomas.zip"
    _source_zip(source, include_campinas=False)

    try:
        extract(source, tmp_path / "campinas.csv", tmp_path / "campinas.json")
    except ValidationError as exc:
        assert "3509502" in str(exc)
    else:
        raise AssertionError("Expected missing Campinas data to be rejected")
