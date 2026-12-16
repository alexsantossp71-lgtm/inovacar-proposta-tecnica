from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sqlite3
import struct
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
from shapely import from_wkb

from app.db import connect, initialize

DEFAULT_SOURCE = "Conjunto de dados aberto do CAR/SICAR"
DEFAULT_SOURCE_URL = "https://consulta.car.gov.br/"
DEFAULT_NOTES = (
    "A ingestão preserva a origem e não certifica regularidade ambiental. "
    "Verifique licença, finalidade, campos pessoais e autorização antes de publicar."
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _ident(value: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_]", "_", value)
    if not safe or safe[0].isdigit():
        safe = "d_" + safe
    return safe[:48]


def _slug(path: Path, layer: str | None = None) -> str:
    stem = _ident(path.stem.lower())
    suffix = "_" + _ident(layer.lower()) if layer else ""
    return (stem + suffix)[:60]


def _sql_ident(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _sql_string(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _record_metadata(
    *, dataset_id: str, table_name: str, dataset_type: str, path: Path,
    source_name: str, source_url: str, source_license: str,
    source_version: str | None, row_count: int, columns: list[dict[str, str]],
    notes: str, layer_info: dict[str, Any] | None = None,
    coverage_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    captured_at = datetime.now(timezone.utc)
    size = path.stat().st_size
    digest = sha256_file(path)
    with connect() as con:
        con.execute("""
            INSERT OR REPLACE INTO dataset_metadata
            (dataset_id, table_name, dataset_type, source_name, source_url,
             source_license, source_version, captured_at, row_count, columns_json,
             notes, file_name, file_size_bytes, sha256, geometry_column, geometry_type, srs_id, coverage_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, [
            dataset_id, table_name, dataset_type, source_name, source_url,
            source_license, source_version, captured_at, row_count,
            json.dumps(columns, ensure_ascii=False), notes, path.name, size, digest,
            (layer_info or {}).get("geometry_column"), (layer_info or {}).get("geometry_type"),
            (layer_info or {}).get("geometry_srs_id") or (layer_info or {}).get("contents_srs_id"),
            json.dumps(coverage_metadata, ensure_ascii=False) if coverage_metadata else None,
        ])
    return {
        "dataset_id": dataset_id, "table_name": table_name,
        "dataset_type": dataset_type, "source_name": source_name,
        "source_url": source_url, "source_license": source_license,
        "source_version": source_version, "captured_at": captured_at.isoformat(),
        "row_count": row_count, "columns": columns, "file_name": path.name,
        "file_size_bytes": size, "sha256": digest, "notes": notes,
        "geometry_column": (layer_info or {}).get("geometry_column"),
        "geometry_type": (layer_info or {}).get("geometry_type"),
        "srs_id": (layer_info or {}).get("geometry_srs_id") or (layer_info or {}).get("contents_srs_id"),
        "coverage_metadata": coverage_metadata,
    }


def ingest_csv(
    file_path: str | Path, *, source_name: str = DEFAULT_SOURCE,
    source_url: str = DEFAULT_SOURCE_URL,
    source_license: str = "Pendente de confirmação",
    source_version: str | None = None, notes: str = DEFAULT_NOTES,
    coverage_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")
    if path.suffix.lower() not in {".csv", ".txt"}:
        raise ValueError("Formato inválido: esperado CSV ou TXT.")
    initialize()
    dataset_id = _slug(path)
    table_name = "car_" + dataset_id
    with path.open("r", encoding="utf-8-sig", errors="strict") as stream:
        first_line = stream.readline()
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    decimal_separator = "," if delimiter == ";" else "."
    with connect() as con:
        con.execute(f"""
            CREATE OR REPLACE TABLE {_sql_ident(table_name)} AS
            SELECT * FROM read_csv(
                {_sql_string(str(path))},
                header = true,
                delim = {_sql_string(delimiter)},
                decimal_separator = {_sql_string(decimal_separator)},
                encoding = 'utf-8',
                sample_size = -1,
                ignore_errors = false,
                null_padding = true,
                auto_detect = true
            )
        """)
        columns = [{"name": row[0], "type": row[1]} for row in con.execute(
            f"DESCRIBE {_sql_ident(table_name)}"
        ).fetchall()]
        count = con.execute(f"SELECT COUNT(*) FROM {_sql_ident(table_name)}").fetchone()[0]
    return _record_metadata(
        dataset_id=dataset_id, table_name=table_name, dataset_type="csv",
        path=path, source_name=source_name, source_url=source_url,
        source_license=source_license, source_version=source_version,
        row_count=count, columns=columns, notes=notes,
        coverage_metadata=coverage_metadata,
    )


def _sqlite_type(declared: str) -> str:
    value = (declared or "").upper()
    if "INT" in value:
        return "BIGINT"
    if any(token in value for token in ("REAL", "FLOA", "DOUB", "NUM", "DEC")):
        return "DOUBLE"
    if "BLOB" in value:
        return "BLOB"
    return "VARCHAR"


def _geometry_bounds(value: bytes | None) -> tuple[float, float, float, float] | None:
    """Lê o envelope XY do cabeçalho GeoPackage Binary, sem decodificar o WKB."""
    if not value or len(value) < 8 or value[:2] != b"GP":
        return None
    flags = value[3]
    envelope_code = (flags >> 1) & 0x07
    envelope_sizes = {1: 4, 2: 6, 3: 6, 4: 8}
    count = envelope_sizes.get(envelope_code)
    if count is None:
        return None
    if count == 0:
        try:
            bounds = from_wkb(value[8:]).bounds
            return tuple(bounds) if len(bounds) == 4 else None
        except Exception:
            return None
    byte_order = "<" if (flags & 1) else ">"
    end = 8 + count * 8
    if len(value) < end:
        return None
    values = struct.unpack(byte_order + ("d" * count), value[8:end])
    # GeoPackage Binary armazena o envelope na ordem min_x, max_x, min_y, max_y.
    return (values[0], values[2], values[1], values[3])


def inspect_gpkg(path: str | Path) -> list[dict[str, Any]]:
    file = Path(path).expanduser().resolve()
    if not file.is_file() or file.suffix.lower() != ".gpkg":
        raise ValueError("Informe um arquivo GeoPackage (.gpkg) existente.")
    uri = f"file:{file.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as con:
        integrity = con.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise ValueError(f"GeoPackage com falha de integridade: {integrity}")
        contents = con.execute("""
            SELECT c.table_name, c.data_type, c.identifier, c.srs_id,
                   g.column_name, g.geometry_type_name, g.srs_id
            FROM gpkg_contents c
            LEFT JOIN gpkg_geometry_columns g ON g.table_name = c.table_name
            WHERE c.data_type IN ('features', 'attributes')
            ORDER BY c.table_name
        """).fetchall()
        return [{
            "table_name": r[0], "data_type": r[1], "identifier": r[2],
            "contents_srs_id": r[3], "geometry_column": r[4],
            "geometry_type": r[5], "geometry_srs_id": r[6],
        } for r in contents]


def ingest_gpkg(
    file_path: str | Path, *, source_name: str = DEFAULT_SOURCE,
    source_url: str = DEFAULT_SOURCE_URL,
    source_license: str = "Pendente de confirmação",
    source_version: str | None = None, notes: str = DEFAULT_NOTES,
    coverage_metadata: dict[str, Any] | None = None,
    include_layers: list[str] | None = None,
) -> list[dict[str, Any]]:
    path = Path(file_path).expanduser().resolve()
    layers = inspect_gpkg(path)
    if include_layers is not None:
        requested = set(include_layers)
        available = {item["table_name"] for item in layers}
        missing = requested - available
        if missing:
            raise ValueError(f"Camadas não encontradas no GeoPackage: {', '.join(sorted(missing))}")
        layers = [item for item in layers if item["table_name"] in requested]
    initialize()
    pending: list[dict[str, Any]] = []
    uri = f"file:{path.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as source, connect() as target:
        source.row_factory = sqlite3.Row
        for layer in layers:
            source_table = layer["table_name"]
            table_name = "car_" + _slug(path, source_table)
            quoted_source = '"' + source_table.replace('"', '""') + '"'
            info = source.execute(f"PRAGMA table_info({quoted_source})").fetchall()
            if not info:
                continue
            definitions = []
            columns = []
            for col in info:
                col_name = col["name"]
                # A coluna geométrica é identificada por gpkg_geometry_columns; preservar como BLOB.
                sql_type = "BLOB" if col_name == layer.get("geometry_column") else _sqlite_type(col["type"] or "")
                definitions.append(f"{_sql_ident(col_name)} {sql_type}")
                columns.append({"name": col_name, "type": sql_type})
            blob_columns = {col["name"] for col in columns if col["type"] == "BLOB"}
            geometry_column = layer.get("geometry_column")
            bbox_columns = ["__bbox_min_x", "__bbox_min_y", "__bbox_max_x", "__bbox_max_y"] if geometry_column else []
            for bbox_column in bbox_columns:
                definitions.append(f"{_sql_ident(bbox_column)} DOUBLE")
                columns.append({"name": bbox_column, "type": "DOUBLE"})
            cursor = source.execute(f"SELECT * FROM {quoted_source}")
            names = [d[0] for d in cursor.description]
            insert_names = names + bbox_columns
            col_types = {col["name"]: col["type"] for col in columns}
            count = 0
            null_token = f"__CAR_NULL_{uuid.uuid4().hex}__"
            max_line_size = 20_000_000
            with tempfile.TemporaryDirectory() as tmp_dir:
                stage_csv = Path(tmp_dir) / "stage.csv"
                with stage_csv.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.writer(stream, delimiter=",", quotechar='"', quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
                    writer.writerow(insert_names)
                    while batch := cursor.fetchmany(1000):
                        for row in batch:
                            record: list[Any] = []
                            row_len = 0
                            for name in names:
                                val = row[name]
                                if val is None:
                                    cell: Any = null_token
                                elif name in blob_columns or isinstance(val, (bytes, bytearray, memoryview)):
                                    cell = bytes(val).hex()
                                elif isinstance(val, str):
                                    cell = val.replace("\x00", "") if "\x00" in val else val
                                else:
                                    cell = val
                                row_len += len(cell) if isinstance(cell, str) else 24
                                record.append(cell)
                            if geometry_column:
                                bounds = _geometry_bounds(row[geometry_column]) or (None, None, None, None)
                                for bval in bounds:
                                    record.append(null_token if bval is None else bval)
                            max_line_size = max(max_line_size, row_len + 65536)
                            writer.writerow(record)
                            count += 1

                if count == 0:
                    target.execute(f"CREATE OR REPLACE TABLE {_sql_ident(table_name)} ({', '.join(definitions)})")
                else:
                    csv_col_map = ", ".join(
                        f"{_sql_string(name)}: {_sql_string('VARCHAR' if name in blob_columns else col_types[name])}"
                        for name in insert_names
                    )
                    select_cols = ", ".join(
                        f"from_hex({_sql_ident(name)}) AS {_sql_ident(name)}"
                        if name in blob_columns
                        else _sql_ident(name)
                        for name in insert_names
                    )
                    target.execute(f"""
                        CREATE OR REPLACE TABLE {_sql_ident(table_name)} AS
                        SELECT {select_cols}
                        FROM read_csv(
                            {_sql_string(stage_csv.as_posix())},
                            header = true,
                            delim = ',',
                            quote = '"',
                            escape = '"',
                            new_line = '\\n',
                            nullstr = {_sql_string(null_token)},
                            max_line_size = {max_line_size},
                            columns = {{{csv_col_map}}}
                        )
                    """)
            pending.append({
                "dataset_id": _slug(path, source_table),
                "table_name": table_name,
                "columns": columns,
                "row_count": count,
                "layer": layer,
            })

    results = []
    for item in pending:
        result = _record_metadata(
            dataset_id=item["dataset_id"], table_name=item["table_name"],
            dataset_type="gpkg", path=path, source_name=source_name,
            source_url=source_url, source_license=source_license,
            source_version=source_version, row_count=item["row_count"],
            columns=item["columns"],
            notes=notes + " Geometrias GeoPackage mantidas como BLOB binário; envelope XY extraído quando disponível para pré-seleção espacial por caixa delimitadora.",
            layer_info=item["layer"],
            coverage_metadata=coverage_metadata,
        )
        result["layer"] = item["layer"]
        results.append(result)
    return results


def ingest_file(file_path: str | Path, **kwargs: Any) -> Any:
    suffix = Path(file_path).suffix.lower()
    if suffix in {".csv", ".txt"}:
        return ingest_csv(file_path, **kwargs)
    if suffix == ".gpkg":
        return ingest_gpkg(file_path, **kwargs)
    raise ValueError("Formato não suportado. Use CSV, TXT ou GeoPackage (.gpkg).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Importa conjuntos CAR CSV ou GeoPackage para DuckDB.")
    parser.add_argument("arquivo")
    parser.add_argument("--fonte", default=DEFAULT_SOURCE)
    parser.add_argument("--url", default=DEFAULT_SOURCE_URL)
    parser.add_argument("--licenca", default="Pendente de confirmação")
    parser.add_argument("--versao", default=None)
    parser.add_argument("--coverage-json", default=None, help="JSON com metadados explícitos de cobertura e validação territorial.")
    args = parser.parse_args()
    coverage_metadata = None
    if args.coverage_json:
        with Path(args.coverage_json).expanduser().open("r", encoding="utf-8") as stream:
            coverage_metadata = json.load(stream)
        if not isinstance(coverage_metadata, dict):
            raise ValueError("--coverage-json deve conter um objeto JSON.")
    result = ingest_file(
        args.arquivo, source_name=args.fonte, source_url=args.url,
        source_license=args.licenca, source_version=args.versao,
        coverage_metadata=coverage_metadata,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
