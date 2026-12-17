#!/usr/bin/env python3
"""Exporta estatísticas MapBiomas de Campinas via Base dos Dados/BigQuery.

Consulta somente o município 3509502. Não escreve no PostGIS/Supabase.
Requer google-cloud-bigquery e Application Default Credentials.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Mapping

TABLE = "basedosdados.br_mapbiomas_estatisticas.cobertura_municipio_classe"
MUNICIPIO = "3509502"
FIRST_YEAR = 1985
LATEST_EXPECTED_YEAR = 2025
MAX_BYTES_BILLED = 2_000_000_000
FIELDS = ["ano", "bioma", "id_classe", "nivel_1", "nivel_2", "nivel_3", "nivel_4", "area_ha", "source_rows"]
ATTRIBUTION = (
    "Projeto MapBiomas – Coleção 11 da Série Anual de Mapas de Cobertura e Uso da Terra do Brasil, "
    "acessado através de https://brasil.mapbiomas.org/downloads/estatisticas/; "
    "distribuição tratada consultada na Base dos Dados."
)


class ExportError(RuntimeError):
    pass


def build_query() -> str:
    return f"""
SELECT
  ano,
  bioma,
  id_classe,
  nivel_1,
  nivel_2,
  nivel_3,
  nivel_4,
  SUM(area) AS area_ha,
  COUNT(*) AS source_rows
FROM `{TABLE}`
WHERE id_municipio = @municipio
  AND ano BETWEEN {FIRST_YEAR} AND {LATEST_EXPECTED_YEAR}
GROUP BY ano, bioma, id_classe, nivel_1, nivel_2, nivel_3, nivel_4
ORDER BY ano, bioma, id_classe
""".strip()


def write_validated_export(rows: Iterable[Mapping], output: Path) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".part")
    count = 0
    years: set[int] = set()
    unique_dimensions: set[tuple] = set()
    digest = hashlib.sha256()
    try:
        with temporary.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                values = dict(row.items()) if hasattr(row, "items") else dict(row)
                try:
                    year = int(values["ano"])
                    area = float(values["area_ha"])
                    source_rows = int(values["source_rows"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise ExportError(f"Linha com esquema ou tipo inválido: {exc}") from exc
                if not FIRST_YEAR <= year <= LATEST_EXPECTED_YEAR:
                    raise ExportError(f"Ano fora da série esperada: {year}")
                if not math.isfinite(area):
                    raise ExportError("Área não finita.")
                if area < 0 or source_rows < 1:
                    raise ExportError("Área negativa ou contagem de linhas de origem inválida.")
                biome = str(values.get("bioma") or "").strip()
                class_id = str(values.get("id_classe") or "").strip()
                if not biome or not class_id:
                    raise ExportError("Bioma e código de classe são obrigatórios.")
                dimensions = (
                    year, biome, class_id,
                    values.get("nivel_1"), values.get("nivel_2"),
                    values.get("nivel_3"), values.get("nivel_4"),
                )
                if dimensions in unique_dimensions:
                    raise ExportError("Linha duplicada para a mesma combinação de ano, bioma e classe.")
                unique_dimensions.add(dimensions)
                normalized = {key: values.get(key) for key in FIELDS}
                normalized["ano"] = year
                normalized["area_ha"] = area
                normalized["source_rows"] = source_rows
                writer.writerow(normalized)
                years.add(year)
                count += 1
        if count == 0:
            raise ExportError("A consulta não retornou registros para Campinas (3509502).")
        if LATEST_EXPECTED_YEAR not in years:
            raise ExportError(
                f"Dados desatualizados: ano mais recente retornado foi {max(years)}; "
                f"a Coleção 11 esperada deve conter {LATEST_EXPECTED_YEAR}. Exportação rejeitada."
            )
        with temporary.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        temporary.replace(output)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return {
        "rows": count,
        "years": sorted(years),
        "latest_year": max(years),
        "sha256": digest.hexdigest(),
        "bytes": output.stat().st_size,
    }


def run_query(project_id: str, output: Path) -> dict:
    try:
        from google.cloud import bigquery
    except ImportError as exc:
        raise ExportError(
            "Dependência ausente. Instale com: pip install 'car-acesso[data]'"
        ) from exc

    try:
        client = bigquery.Client(project=project_id)
        query = build_query()
        dry_config = bigquery.QueryJobConfig(
            dry_run=True,
            use_query_cache=False,
            query_parameters=[bigquery.ScalarQueryParameter("municipio", "STRING", MUNICIPIO)],
        )
        estimate = client.query(query, job_config=dry_config)
        bytes_processed = int(estimate.total_bytes_processed or 0)
        if bytes_processed > MAX_BYTES_BILLED:
            raise ExportError(
                f"Estimativa de leitura ({bytes_processed} bytes) excede o teto "
                f"de {MAX_BYTES_BILLED} bytes; consulta cancelada."
            )
        job_config = bigquery.QueryJobConfig(
            use_query_cache=True,
            maximum_bytes_billed=MAX_BYTES_BILLED,
            query_parameters=[bigquery.ScalarQueryParameter("municipio", "STRING", MUNICIPIO)],
        )
        job = client.query(query, job_config=job_config)
        result = write_validated_export(job.result(page_size=5000), output)
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(
            "Falha ao consultar BigQuery. Verifique ADC, permissões de leitura e o projeto "
            f"de faturamento/sandbox: {exc}"
        ) from exc

    manifest = {
        "manifest_schema_version": 1,
        "dataset": "mapbiomas_collection_11_campinas_municipal_statistics",
        "municipio_ibge": MUNICIPIO,
        "municipio_nome": "Campinas",
        "table": TABLE,
        "provider": "Base dos Dados / BigQuery",
        "source_organization": "Projeto MapBiomas",
        "collection": "11",
        "expected_year_range": [FIRST_YEAR, LATEST_EXPECTED_YEAR],
        "query_bytes_processed": bytes_processed,
        "billing_project_id": project_id,
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "file": output.name,
        "ingestion_status": "not_ingested",
        "attribution": ATTRIBUTION,
        "validation": result,
        "limitations": [
            "A exportação é estatística municipal, não identifica imóveis rurais individuais.",
            "A área é área classificada por raster de 30 m, não área legal do município ou de imóvel.",
            "Não somar todas as linhas para obter uma área total: anos, biomas e classes são dimensões distintas.",
            "Os níveis da legenda são hierárquicos; não somar simultaneamente classes-pai e classes-filha.",
            "Códigos e hierarquia de classes devem ser conferidos com o dicionário da Coleção 11.",
            "Nenhum dado foi gravado no PostGIS/Supabase por este comando.",
        ],
    }
    manifest_path = output.with_suffix(output.suffix + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"output": str(output), "manifest": str(manifest_path), **result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-id",
        default=os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GCLOUD_PROJECT"),
        help="Projeto Google Cloud para faturamento/sandbox (ou GOOGLE_CLOUD_PROJECT).",
    )
    parser.add_argument("--output", type=Path, default=Path("data/external/mapbiomas_campinas_c11.csv"))
    args = parser.parse_args(argv)
    if not args.project_id:
        parser.error("Informe --project-id ou configure GOOGLE_CLOUD_PROJECT.")
    try:
        print(json.dumps(run_query(args.project_id, args.output), ensure_ascii=False, indent=2))
    except ExportError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
