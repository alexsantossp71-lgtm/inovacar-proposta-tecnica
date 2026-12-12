"""Persistência geográfica para a futura API multiusuário.

O adaptador é separado do db.py/DuckDB: o protótipo local continua funcionando
sem PostgreSQL. Não exponha este serviço até concluir autorização, autenticação,
classificação de dados e testes operacionais.
"""
from __future__ import annotations

import json
import os
from typing import Any, Iterable

try:
    import psycopg
    from psycopg.types.json import Jsonb
except ImportError as exc:  # pragma: no cover - extra opcional
    psycopg = None
    Jsonb = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


def _dsn(value: str | None = None) -> str:
    """Resolve a DSN explícita ou as variáveis sincronizadas pelo Supabase/Vercel.

    Prioriza a conexão sem pool para evitar incompatibilidades do pooler
    transacional com operações de sessão. A DSN nunca deve ser exposta ao cliente.
    """
    dsn = value or next(
        (os.getenv(name) for name in (
            "CAR_ACESSO_POSTGRES_DSN",
            "POSTGRES_URL_NON_POOLING",
            "POSTGRES_URL",
            "DATABASE_URL",
        ) if os.getenv(name)),
        None,
    )
    if not dsn:
        raise RuntimeError(
            "Configure CAR_ACESSO_POSTGRES_DSN ou POSTGRES_URL_NON_POOLING/POSTGRES_URL."
        )
    return dsn


def dsn_configured() -> bool:
    return any(os.getenv(name) for name in (
        "CAR_ACESSO_POSTGRES_DSN", "POSTGRES_URL_NON_POOLING",
        "POSTGRES_URL", "DATABASE_URL",
    ))


def connect(dsn: str | None = None):
    if psycopg is None:
        raise RuntimeError("Instale o extra PostgreSQL: pip install -e '.[postgres]'") from _IMPORT_ERROR
    return psycopg.connect(_dsn(dsn), options='-c search_path=public,extensions', prepare_threshold=None)


def initialize(dsn: str | None = None) -> None:
    """Cria o esquema de armazenamento e os índices necessários."""
    with connect(dsn) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS postgis")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS car_datasets (
                dataset_id TEXT PRIMARY KEY,
                metadata JSONB NOT NULL,
                imported_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS car_features (
                feature_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                dataset_id TEXT NOT NULL REFERENCES car_datasets(dataset_id) ON DELETE CASCADE,
                attributes JSONB NOT NULL,
                geom geometry(Geometry),
                source_srid INTEGER
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_dataset_idx ON car_features (dataset_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_geom_gist ON car_features USING GIST (geom)")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_attributes_gin ON car_features USING GIN (attributes)")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_cod_imovel_idx ON car_features ((attributes ->> 'cod_imovel'))")


def _gpkg_wkb(value: Any) -> bytes | None:
    """Remove o cabeçalho GeoPackage Binary e retorna o WKB para PostGIS."""
    if not isinstance(value, (bytes, bytearray, memoryview)):
        return None
    blob = bytes(value)
    if len(blob) < 8 or blob[:2] != b"GP":
        return None
    envelope_code = (blob[3] >> 1) & 0x07
    envelope_sizes = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}
    if envelope_code not in envelope_sizes:
        raise ValueError(f"Código de envelope GeoPackage inválido: {envelope_code}")
    offset = 8 + envelope_sizes[envelope_code] * 8
    return blob[offset:] if len(blob) > offset else None


def _insert_batch(conn: Any, dataset_id: str, records: Iterable[tuple[dict[str, Any], bytes | None, int | None]]) -> int:
    count = 0
    with conn.cursor() as cur:
        for attributes, wkb, srid in records:
            cur.execute("""
                INSERT INTO car_features (dataset_id, attributes, geom, source_srid)
                VALUES (%s, %s, ST_SetSRID(ST_GeomFromWKB(%s), %s), %s)
            """, (dataset_id, Jsonb(attributes), wkb, srid or 0, srid))
            count += 1
    return count


def replace_dataset(metadata: dict[str, Any], batches: Iterable[Iterable[tuple[dict[str, Any], bytes | None, int | None]]], dsn: str | None = None) -> int:
    """Substitui atomicamente um conjunto, mantendo metadados e feições coerentes."""
    dataset_id = str(metadata["dataset_id"])
    if not dataset_id or len(dataset_id) > 160:
        raise ValueError("dataset_id inválido.")
    if Jsonb is None:
        raise RuntimeError("Instale o extra PostgreSQL: pip install -e '.[postgres]'")
    total = 0
    with connect(dsn) as conn:
        conn.execute("""
            INSERT INTO car_datasets (dataset_id, metadata)
            VALUES (%s, %s)
            ON CONFLICT (dataset_id) DO UPDATE SET metadata = EXCLUDED.metadata, imported_at = now()
        """, (dataset_id, Jsonb(metadata)))
        conn.execute("DELETE FROM car_features WHERE dataset_id = %s", (dataset_id,))
        for batch in batches:
            total += _insert_batch(conn, dataset_id, batch)
    return total


def query_features(dataset_id: str, *, filters: dict[str, Any] | None = None, bbox: tuple[float, float, float, float] | None = None, srid: int | None = None, limit: int = 100, offset: int = 0, dsn: str | None = None) -> dict[str, Any]:
    """Consulta paginada por atributos JSONB e interseção espacial PostGIS."""
    if not 1 <= limit <= 500 or offset < 0:
        raise ValueError("Paginação fora dos limites permitidos.")
    filters = filters or {}
    if len(filters) > 20:
        raise ValueError("O limite é de 20 filtros por consulta.")
    clauses = ["dataset_id = %s"]
    params: list[Any] = [dataset_id]
    for key, value in filters.items():
        if not isinstance(key, str) or not key or len(key) > 128:
            raise ValueError("Nome de campo inválido.")
        if isinstance(value, list):
            if len(value) > 100:
                raise ValueError(f"O filtro {key} excede 100 valores.")
            if not value:
                clauses.append("FALSE")
            else:
                clauses.append("(attributes ->> %s) = ANY(%s)")
                params.extend([key, [str(item) for item in value]])
        elif value is None:
            clauses.append("((attributes -> %s) IS NULL OR (attributes -> %s) = 'null'::jsonb)")
            params.extend([key, key])
        else:
            clauses.append("(attributes ->> %s) = %s")
            params.extend([key, str(value)])
    if bbox is not None:
        min_x, min_y, max_x, max_y = bbox
        if min_x >= max_x or min_y >= max_y or srid is None or srid <= 0:
            raise ValueError("BBox/SRID inválidos.")
        clauses.append("geom IS NOT NULL AND source_srid IS NOT NULL AND source_srid > 0 AND ST_Intersects(geom, ST_Transform(ST_MakeEnvelope(%s, %s, %s, %s, %s), source_srid))")
        params.extend([min_x, min_y, max_x, max_y, srid])
    where = " AND ".join(clauses)
    with connect(dsn) as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM car_features WHERE {where}", params).fetchone()[0]
        rows = conn.execute(f"""
            SELECT attributes, CASE WHEN geom IS NULL OR source_srid IS NULL OR source_srid <= 0 THEN NULL ELSE ST_AsGeoJSON(ST_Transform(geom, 4326))::jsonb END
            FROM car_features WHERE {where} ORDER BY feature_id LIMIT %s OFFSET %s
        """, [*params, limit, offset]).fetchall()
    return {"dataset_id": dataset_id, "total": total, "limit": limit, "offset": offset,
            "records": [{"properties": row[0], "geometry": row[1]} for row in rows]}
