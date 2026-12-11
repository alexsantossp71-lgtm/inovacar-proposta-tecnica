from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

from app.db import connect, initialize

DEFAULT_SOURCE = "Conjunto de dados aberto do CAR/SICAR"
DEFAULT_SOURCE_URL = "https://consulta.car.gov.br/"
DEFAULT_NOTES = (
    "A ingestão não altera os dados de origem. Verifique licença, termos de uso, "
    "campos pessoais e autorização antes de publicar ou redistribuir resultados."
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def quote_sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def ingest_csv(
    file_path: str | Path,
    *,
    source_name: str = DEFAULT_SOURCE,
    source_url: str = DEFAULT_SOURCE_URL,
    source_license: str = "Pendente de confirmação",
    source_version: str | None = None,
    notes: str = DEFAULT_NOTES,
) -> dict[str, Any]:
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")
    if path.suffix.lower() not in {".csv", ".txt"}:
        raise ValueError("A primeira versão aceita CSV/TXT. Shapefile e GeoJSON ficam para a próxima etapa.")

    initialize()
    path_sql = quote_sql_string(str(path))
    with connect() as con:
        con.execute(f"""
            CREATE OR REPLACE TABLE car_records AS
            SELECT * FROM read_csv_auto(
                {path_sql},
                header = true,
                sample_size = 20000,
                ignore_errors = false,
                null_padding = true
            )
        """)
        description = con.execute("DESCRIBE car_records").fetchall()
        columns = [{"name": row[0], "type": row[1]} for row in description]
        row_count = con.execute("SELECT COUNT(*) FROM car_records").fetchone()[0]
        captured_at = datetime.now(timezone.utc)
        con.execute("DELETE FROM dataset_metadata WHERE dataset_id = 'car'")
        con.execute("""
            INSERT INTO dataset_metadata
            VALUES ('car', ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            source_name, source_url, source_license, source_version,
            captured_at, row_count, json.dumps(columns, ensure_ascii=False), notes
        ])

    return {
        "dataset_id": "car",
        "source_name": source_name,
        "source_url": source_url,
        "source_license": source_license,
        "source_version": source_version,
        "captured_at": captured_at.isoformat(),
        "row_count": row_count,
        "columns": columns,
        "file_name": path.name,
        "file_size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
        "notes": notes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa um CSV autorizado para o CAR Acesso.")
    parser.add_argument("arquivo", help="Caminho local do CSV")
    parser.add_argument("--fonte", default=DEFAULT_SOURCE)
    parser.add_argument("--url", default=DEFAULT_SOURCE_URL)
    parser.add_argument("--licenca", default="Pendente de confirmação")
    parser.add_argument("--versao", default=None)
    args = parser.parse_args()
    result = ingest_csv(
        args.arquivo,
        source_name=args.fonte,
        source_url=args.url,
        source_license=args.licenca,
        source_version=args.versao,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
