#!/usr/bin/env python3
"""Extract MapBiomas Collection 11 municipal land-cover statistics for Campinas.

The source is public municipal context data (hectares by class and year), not
property-level observations. The script never writes to PostGIS.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

IBGE_CODE = "3509502"
SOURCE_NAME = "Projeto MapBiomas – Coleção 11 da Série Anual de Mapas de Cobertura e Uso da Terra do Brasil"
SOURCE_PAGE = "https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/"
EXPECTED_SHEET = "COVERAGE_11"
EXPECTED_YEARS = [f"y{year}" for year in range(1985, 2026)]


class ValidationError(ValueError):
    pass


def _find_workbook(archive_path: Path, destination: Path) -> Path:
    with zipfile.ZipFile(archive_path) as outer:
        workbooks = [name for name in outer.namelist() if name.lower().endswith(".xlsx")]
        if len(workbooks) != 1:
            raise ValidationError(f"Esperado exatamente um XLSX no pacote; encontrados: {workbooks}")
        info = outer.getinfo(workbooks[0])
        if info.file_size > 1_000_000_000:
            raise ValidationError("XLSX interno excede o limite de 1 GB.")
        destination.write_bytes(outer.read(info))
    return destination


def extract(input_zip: Path, output_csv: Path, output_manifest: Path) -> dict:
    input_sha = hashlib.sha256(input_zip.read_bytes()).hexdigest()
    with TemporaryDirectory(prefix="mapbiomas-campinas-") as tmp:
        workbook_path = _find_workbook(input_zip, Path(tmp) / "source.xlsx")
        workbook = load_workbook(workbook_path, read_only=True, data_only=True)
        if EXPECTED_SHEET not in workbook.sheetnames:
            raise ValidationError(f"Planilha {EXPECTED_SHEET!r} não encontrada.")
        sheet = workbook[EXPECTED_SHEET]
        iterator = sheet.iter_rows(values_only=True)
        header = next(iterator, None)
        if not header:
            raise ValidationError("Planilha de cobertura sem cabeçalho.")
        columns = {str(value).strip(): index for index, value in enumerate(header) if value is not None}
        required = {"geocode", "municipality", "state", "biome", "class", "class_level_0",
                    "class_level_1", "class_level_2", *EXPECTED_YEARS}
        missing = required - columns.keys()
        if missing:
            raise ValidationError(f"Colunas obrigatórias ausentes: {sorted(missing)}")

        records = []
        seen = set()
        for row_number, row in enumerate(iterator, start=2):
            code = str(row[columns["geocode"]]).strip() if row[columns["geocode"]] is not None else ""
            if code != IBGE_CODE:
                continue
            municipality = str(row[columns["municipality"]]).strip()
            state = str(row[columns["state"]]).strip()
            biome = str(row[columns["biome"]]).strip()
            class_code = row[columns["class"]]
            if municipality != "Campinas" or state != "São Paulo" or not biome:
                raise ValidationError(f"Identificação territorial inconsistente na linha {row_number}.")
            key = (biome, class_code)
            if key in seen:
                raise ValidationError(f"Registro duplicado bioma/classe: {key!r}")
            seen.add(key)
            record = {
                "geocode": IBGE_CODE,
                "municipality": municipality,
                "state": state,
                "biome": biome,
                "class_code": class_code,
                "class_level_0": row[columns["class_level_0"]],
                "class_level_1": row[columns["class_level_1"]],
                "class_level_2": row[columns["class_level_2"]],
            }
            for year in EXPECTED_YEARS:
                value = row[columns[year]]
                if value is None:
                    raise ValidationError(f"Valor ausente em {year}, linha {row_number}.")
                try:
                    numeric = float(value)
                except (TypeError, ValueError) as exc:
                    raise ValidationError(f"Valor não numérico em {year}, linha {row_number}.") from exc
                if not math.isfinite(numeric) or numeric < 0:
                    raise ValidationError(f"Valor inválido em {year}, linha {row_number}: {value!r}")
                record[year] = numeric
            records.append(record)
        workbook.close()

    if not records:
        raise ValidationError(f"Nenhum registro encontrado para o código IBGE {IBGE_CODE}.")
    totals = {year: sum(record[year] for record in records) for year in EXPECTED_YEARS}
    if max(totals.values()) - min(totals.values()) > 0.01:
        raise ValidationError("A soma municipal por ano varia mais de 0,01 ha; revisar a estrutura antes de publicar.")

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["geocode", "municipality", "state", "biome", "class_code",
                  "class_level_0", "class_level_1", "class_level_2", *EXPECTED_YEARS]
    with output_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)

    manifest = {
        "dataset": "mapbiomas_collection_11_campinas_municipal_land_cover",
        "source": SOURCE_NAME,
        "source_page": SOURCE_PAGE,
        "source_file_sha256": input_sha,
        "source_collection": "11",
        "source_period": "1985-2025",
        "municipality": "Campinas",
        "state": "São Paulo",
        "ibge_code": IBGE_CODE,
        "unit": "hectares",
        "sheet": EXPECTED_SHEET,
        "rows": len(records),
        "biomes": sorted({record["biome"] for record in records}),
        "years": [1985, 2025],
        "municipal_area_sum_ha_by_year": {
            year: round(totals[year], 6) for year in ("y1985", "y2025")
        },
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "output_csv_sha256": hashlib.sha256(output_csv.read_bytes()).hexdigest(),
        "attribution": "Projeto MapBiomas – Coleção 11 da Série Anual de Mapas de Cobertura e Uso da Terra do Brasil.",
        "limitations": [
            "Estatística municipal agregada por classe; não representa medições de imóveis rurais individuais.",
            "Não deve ser espacializada ou atribuída a imóveis CAR específicos.",
            "Valores descrevem classificação anual de cobertura e uso da terra derivada de imagens de satélite."
        ],
        "ingestion_status": "not_ingested",
    }
    output_manifest.parent.mkdir(parents=True, exist_ok=True)
    output_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="ZIP do artefato de aquisição MapBiomas.")
    parser.add_argument("--output", type=Path, default=Path("data/external/mapbiomas_campinas_collection11.csv"))
    parser.add_argument("--manifest", type=Path, default=Path("data/external/mapbiomas_campinas_collection11.manifest.json"))
    args = parser.parse_args()
    manifest = extract(args.input, args.output, args.manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
