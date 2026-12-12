"""Migra conjuntos já importados no DuckDB local para PostgreSQL/PostGIS.

Uso:
  CAR_ACESSO_POSTGRES_DSN=postgresql://... python -m app.migrate_postgis
  CAR_ACESSO_POSTGRES_DSN=... python -m app.migrate_postgis --dataset sp_campinas_app_app

Cada conjunto é substituído atomicamente no destino. Execute primeiro em
homologação e confirme licenças e autorização dos dados.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
from typing import Any, Iterator

from app.db import connect as duckdb_connect, initialize as initialize_duckdb
from app.postgis import _gpkg_wkb, initialize as initialize_postgis, replace_dataset


def _json_safe(value: Any) -> Any:
    if isinstance(value, memoryview):
        return {"encoding": "base64", "value": base64.b64encode(value.tobytes()).decode("ascii")}
    if isinstance(value, (bytes, bytearray)):
        return {"encoding": "base64", "value": base64.b64encode(bytes(value)).decode("ascii")}
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _dataset_rows(metadata: dict[str, Any], batch_size: int = 1000) -> Iterator[list[tuple[dict[str, Any], bytes | None, int | None]]]:
    table = '"' + metadata["table_name"].replace('"', '""') + '"'
    geometry_column = metadata.get("geometry_column")
    srid = metadata.get("srs_id")
    with duckdb_connect() as source:
        columns = [row[0] for row in source.execute(f"DESCRIBE {table}").fetchall()]
        cursor = source.execute(f"SELECT * FROM {table}")
        indexes = {name: index for index, name in enumerate(columns)}
        while rows := cursor.fetchmany(batch_size):
            batch = []
            for row in rows:
                geometry = _gpkg_wkb(row[indexes[geometry_column]]) if geometry_column else None
                attrs = {
                    name: _json_safe(value)
                    for name, value in zip(columns, row)
                    if name != geometry_column and not name.startswith("__bbox_")
                }
                batch.append((attrs, geometry, int(srid) if geometry and srid else None))
            yield batch


def main() -> None:
    parser = argparse.ArgumentParser(description="Migra conjuntos DuckDB para PostgreSQL/PostGIS.")
    parser.add_argument("--dataset", help="Migra apenas o dataset_id informado.")
    parser.add_argument("--batch-size", type=int, default=1000)
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 10000:
        parser.error("--batch-size deve estar entre 1 e 10000.")
    initialize_duckdb()
    initialize_postgis()
    with duckdb_connect() as source:
        rows = source.execute("""
            SELECT dataset_id, table_name, dataset_type, source_name, source_url,
                   source_license, source_version, captured_at, row_count,
                   columns_json, notes, file_name, file_size_bytes, sha256,
                   geometry_column, geometry_type, srs_id
            FROM dataset_metadata ORDER BY dataset_id
        """).fetchall()
    selected = [row for row in rows if args.dataset is None or row[0] == args.dataset]
    if args.dataset and not selected:
        parser.error(f"Dataset não encontrado no DuckDB: {args.dataset}")
    for row in selected:
        metadata = {
            "dataset_id": row[0], "table_name": row[1], "dataset_type": row[2],
            "source_name": row[3], "source_url": row[4], "source_license": row[5],
            "source_version": row[6],
            "captured_at": row[7].isoformat() if row[7] else None,
            "row_count": row[8],
            "columns": json.loads(row[9]) if isinstance(row[9], str) else row[9],
            "notes": row[10], "file_name": row[11], "file_size_bytes": row[12],
            "sha256": row[13], "geometry_column": row[14],
            "geometry_type": row[15], "srs_id": row[16],
        }
        count = replace_dataset(metadata, _dataset_rows(metadata, args.batch_size))
        if count != metadata["row_count"]:
            raise RuntimeError(f"{metadata['dataset_id']}: destino recebeu {count}, origem declara {metadata['row_count']} registros.")
        print(json.dumps({"dataset_id": metadata["dataset_id"], "rows_migrated": count,
                          "geometry": bool(metadata["geometry_column"]), "srid": metadata["srs_id"]},
                         ensure_ascii=False))
    print(f"Migração concluída: {len(selected)} conjunto(s).")


if __name__ == "__main__":
    main()
