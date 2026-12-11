from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb

DB_PATH = Path(os.getenv("CAR_ACESSO_DB_PATH", "./data/car_acesso.duckdb"))


def connect() -> duckdb.DuckDBPyConnection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(DB_PATH))


def initialize() -> None:
    with connect() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS dataset_metadata (
                dataset_id VARCHAR PRIMARY KEY,
                source_name VARCHAR NOT NULL,
                source_url VARCHAR,
                source_license VARCHAR,
                source_version VARCHAR,
                captured_at TIMESTAMP NOT NULL,
                row_count BIGINT NOT NULL,
                columns_json JSON NOT NULL,
                notes VARCHAR
            )
        """)


def get_metadata() -> dict[str, Any] | None:
    initialize()
    with connect() as con:
        row = con.execute("""
            SELECT dataset_id, source_name, source_url, source_license,
                   source_version, captured_at, row_count, columns_json, notes
            FROM dataset_metadata WHERE dataset_id = 'car'
        """).fetchone()
    if not row:
        return None
    import json
    return {
        "dataset_id": row[0],
        "source_name": row[1],
        "source_url": row[2],
        "source_license": row[3],
        "source_version": row[4],
        "captured_at": row[5].isoformat() if row[5] else None,
        "row_count": row[6],
        "columns": json.loads(row[7]) if row[7] else [],
        "notes": row[8],
    }


def table_exists() -> bool:
    initialize()
    with connect() as con:
        return con.execute("""
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_name = 'car_records'
        """).fetchone()[0] > 0
