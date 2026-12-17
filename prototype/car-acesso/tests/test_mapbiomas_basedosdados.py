from __future__ import annotations

import csv

import pytest

from scripts.exportar_mapbiomas_basedosdados import (
    ExportError,
    build_query,
    write_validated_export,
)


def _row(year=2025, biome="Mata Atlântica", area=123.4):
    return {
        "ano": year,
        "bioma": biome,
        "id_classe": "3",
        "nivel_1": "Floresta",
        "nivel_2": "Formação Florestal",
        "nivel_3": "Formação Florestal",
        "nivel_4": "Formação Florestal",
        "area_ha": area,
        "source_rows": 1,
    }


def test_query_is_scoped_to_campinas_and_uses_partition_year_filter():
    query = build_query()
    assert "basedosdados.br_mapbiomas_estatisticas.cobertura_municipio_classe" in query
    assert "id_municipio = @municipio" in query
    assert "ano BETWEEN 1985 AND 2025" in query
    assert "SUM(area) AS area_ha" in query
    assert "GROUP BY ano, bioma, id_classe" in query


def test_export_writes_csv_and_hashes_it(tmp_path):
    output = tmp_path / "campinas.csv"
    result = write_validated_export([_row(), _row(biome="Cerrado", area=4.5)], output)

    assert result["rows"] == 2
    assert result["latest_year"] == 2025
    assert result["bytes"] == output.stat().st_size
    with output.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["bioma"] for row in rows] == ["Mata Atlântica", "Cerrado"]


def test_export_rejects_stale_data_and_preserves_existing_file(tmp_path):
    output = tmp_path / "campinas.csv"
    output.write_text("existing", encoding="utf-8")

    with pytest.raises(ExportError, match="Dados desatualizados"):
        write_validated_export([_row(year=2024)], output)

    assert output.read_text(encoding="utf-8") == "existing"


def test_export_rejects_negative_area(tmp_path):
    with pytest.raises(ExportError, match="Área negativa"):
        write_validated_export([_row(area=-1)], tmp_path / "bad.csv")


def test_export_rejects_empty_result(tmp_path):
    with pytest.raises(ExportError, match="não retornou registros"):
        write_validated_export([], tmp_path / "empty.csv")


def test_export_rejects_non_finite_area(tmp_path):
    for invalid in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ExportError, match="não finita"):
            write_validated_export([_row(area=invalid)], tmp_path / "invalid.csv")


def test_export_rejects_missing_biome_or_class(tmp_path):
    for field in ("bioma", "id_classe"):
        row = _row()
        row[field] = ""
        with pytest.raises(ExportError, match="obrigatórios"):
            write_validated_export([row], tmp_path / f"missing-{field}.csv")


def test_export_rejects_duplicate_dimension_rows(tmp_path):
    row = _row()
    with pytest.raises(ExportError, match="duplicada"):
        write_validated_export([row, row], tmp_path / "duplicate.csv")


def test_export_does_not_publish_misleading_cross_year_total(tmp_path):
    result = write_validated_export([_row()], tmp_path / "campinas.csv")
    assert "area_ha_sum_across_years_biomes_and_classes" not in result
