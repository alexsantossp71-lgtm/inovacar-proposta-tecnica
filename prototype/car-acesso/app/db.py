from __future__ import annotations

import os
from pathlib import Path
from typing import Any


DB_PATH = Path(os.getenv("CAR_ACESSO_DB_PATH", "./data/car_acesso.duckdb"))


def connect():
    # Importação tardia: a implantação serverless PostGIS não precisa carregar DuckDB.
    try:
        import duckdb
    except ImportError as exc:
        raise RuntimeError("DuckDB não está instalado neste ambiente. Use o backend PostGIS.") from exc
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(DB_PATH))


def initialize() -> None:
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS dataset_metadata (
                dataset_id VARCHAR PRIMARY KEY,
                table_name VARCHAR NOT NULL,
                dataset_type VARCHAR NOT NULL DEFAULT 'csv',
                source_name VARCHAR NOT NULL,
                source_url VARCHAR,
                source_license VARCHAR,
                source_version VARCHAR,
                captured_at TIMESTAMP NOT NULL,
                row_count BIGINT NOT NULL,
                columns_json JSON NOT NULL,
                notes VARCHAR,
                file_name VARCHAR,
                file_size_bytes BIGINT,
                sha256 VARCHAR,
                geometry_column VARCHAR,
                geometry_type VARCHAR,
                srs_id INTEGER,
                coverage_json JSON
            )
        """)
        existing = {row[1] for row in con.execute("PRAGMA table_info('dataset_metadata')").fetchall()}
        migrations = {
            "table_name": "VARCHAR",
            "dataset_type": "VARCHAR DEFAULT 'csv'",
            "file_name": "VARCHAR",
            "file_size_bytes": "BIGINT",
            "sha256": "VARCHAR",
            "geometry_column": "VARCHAR",
            "geometry_type": "VARCHAR",
            "srs_id": "INTEGER",
            "coverage_json": "JSON",
        }
        for name, sql_type in migrations.items():
            if name not in existing:
                con.execute(f"ALTER TABLE dataset_metadata ADD COLUMN {name} {sql_type}")
        # Compatibilidade com bancos criados pelo MVP anterior.
        con.execute("""
            UPDATE dataset_metadata
            SET table_name = 'car_records'
            WHERE table_name IS NULL AND dataset_id = 'car'
        """)
        con.execute("""
            UPDATE dataset_metadata SET dataset_type = 'csv'
            WHERE dataset_type IS NULL
        """)


def list_metadata() -> list[dict[str, Any]]:
    initialize()
    with connect() as con:
        rows = con.execute("""
            SELECT dataset_id, table_name, dataset_type, source_name, source_url,
                   source_license, source_version, captured_at, row_count,
                   columns_json, notes, file_name, file_size_bytes, sha256,
                   geometry_column, geometry_type, srs_id, coverage_json
            FROM dataset_metadata ORDER BY captured_at DESC, dataset_id
        """).fetchall()
    import json
    result = []
    for row in rows:
        result.append({
            "dataset_id": row[0], "table_name": row[1], "dataset_type": row[2],
            "source_name": row[3], "source_url": row[4], "source_license": row[5],
            "source_version": row[6], "captured_at": row[7].isoformat() if row[7] else None,
            "row_count": row[8], "columns": json.loads(row[9]) if row[9] else [],
            "notes": row[10], "file_name": row[11], "file_size_bytes": row[12],
            "sha256": row[13], "geometry_column": row[14],
            "geometry_type": row[15], "srs_id": row[16],
            "coverage_metadata": (json.loads(row[17]) if isinstance(row[17], str) and row[17] else row[17]),
        })
    return result


def get_metadata(dataset_id: str | None = None) -> dict[str, Any] | None:
    items = list_metadata()
    if not items:
        return None
    if dataset_id is None:
        return items[0]
    return next((item for item in items if item["dataset_id"] == dataset_id), None)


def table_exists(table_name: str = "car_records") -> bool:
    initialize()
    with connect() as con:
        return con.execute("""
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_name = ?
        """, [table_name]).fetchone()[0] > 0
