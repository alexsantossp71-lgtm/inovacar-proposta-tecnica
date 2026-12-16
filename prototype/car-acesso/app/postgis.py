"""Persistência geográfica e carga em massa para PostgreSQL/PostGIS.

O adaptador é separado do db.py/DuckDB: o protótipo local continua funcionando
sem PostgreSQL. A DSN nunca deve ser exposta ao cliente ou registrada em logs.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

try:
    import psycopg
    from psycopg.types.json import Jsonb
except ImportError as exc:  # pragma: no cover - extra opcional
    psycopg = None
    Jsonb = None
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


DSN_ENV_PRIORITY: tuple[str, ...] = (
    "CAR_ACESSO_POSTGRES_DSN",
    "POSTGRES_URL_NON_POOLING",
    "POSTGRES_URL",
    "DATABASE_URL",
)

_NON_LIBPQ_QUERY_PARAMS = frozenset({
    "pgbouncer",
    "supa",
    "connection_limit",
    "pool_timeout",
    "schema",
})

_LOCAL_HOSTS = frozenset({"", "localhost", "127.0.0.1", "::1"})


def load_local_env(env_path: Path | None = None) -> Path | None:
    """Carrega variáveis de arquivo .env local sem sobrescrever o ambiente atual."""
    candidate = env_path or (Path(__file__).resolve().parents[1] / ".env")
    if not candidate.is_file():
        return None
    for raw_line in candidate.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if not key or value == "[SENSITIVE]":
            continue
        os.environ.setdefault(key, value)
    return candidate


def redact_dsn(value: str | None) -> str:
    """Remove senha e segredos de uma string DSN antes de qualquer log."""
    if not value:
        return ""
    text = str(value).strip()
    if "://" in text:
        try:
            parts = urlsplit(text)
            netloc = parts.netloc
            if "@" in netloc:
                userinfo, hostpart = netloc.rsplit("@", 1)
                if ":" in userinfo:
                    user, _ = userinfo.split(":", 1)
                    userinfo = f"{user}:***"
                else:
                    userinfo = "***"
                netloc = f"{userinfo}@{hostpart}"
            if parts.query:
                filtered = [
                    (k, "***" if k.lower() in {"password", "pass", "secret", "token"} else v)
                    for k, v in parse_qsl(parts.query, keep_blank_values=True)
                ]
                query = urlencode(filtered)
            else:
                query = ""
            return urlunsplit((parts.scheme, netloc, parts.path, query, ""))
        except Exception:
            return "<dsn-redacted>"
    redacted = re.sub(r"(?i)(password|pass)\s*=\s*(?:'[^']*'|\S+)", r"\1=***", text)
    return redacted


def _sanitize_dsn(raw_dsn: str) -> tuple[str, dict[str, Any]]:
    """Normaliza URI PostgreSQL removendo parâmetros específicos de poolers/ORMs."""
    text = raw_dsn.strip()
    info: dict[str, Any] = {
        "host": None,
        "port": None,
        "dbname": None,
        "sslmode": None,
        "is_local": False,
        "redacted": redact_dsn(text),
    }
    if "://" in text:
        parts = urlsplit(text)
        info["host"] = parts.hostname or ""
        info["port"] = parts.port or 5432
        info["dbname"] = parts.path.lstrip("/") or None
        info["is_local"] = (parts.hostname or "").lower() in _LOCAL_HOSTS or (parts.hostname or "").startswith("/")
        query_items = parse_qsl(parts.query, keep_blank_values=True)
        clean_items: list[tuple[str, str]] = []
        for k, v in query_items:
            if k.lower() == "sslmode":
                info["sslmode"] = v
            if k.lower() in _NON_LIBPQ_QUERY_PARAMS:
                continue
            clean_items.append((k, v))
        if len(clean_items) != len(query_items):
            text = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(clean_items), parts.fragment))
    else:
        host_match = re.search(r"(?i)\bhost\s*=\s*'?([^\s']+)", text)
        port_match = re.search(r"(?i)\bport\s*=\s*'?(\d+)", text)
        db_match = re.search(r"(?i)\bdbname\s*=\s*'?([^\s']+)", text)
        ssl_match = re.search(r"(?i)\bsslmode\s*=\s*'?([^\s']+)", text)
        host = host_match.group(1) if host_match else ""
        info["host"] = host
        info["port"] = int(port_match.group(1)) if port_match else 5432
        info["dbname"] = db_match.group(1) if db_match else None
        info["sslmode"] = ssl_match.group(1) if ssl_match else None
        info["is_local"] = host.lower() in _LOCAL_HOSTS or host.startswith("/")
    return text, info


def dsn_source_name() -> str | None:
    """Informa o nome da variável de ambiente selecionada, sem expor seu valor."""
    for name in DSN_ENV_PRIORITY:
        value = os.getenv(name)
        if value and value != "[SENSITIVE]":
            return name
    return None


def _dsn(value: str | None = None) -> str:
    """Resolve a DSN explícita ou as variáveis sincronizadas pelo Supabase/Vercel.

    Prioriza a conexão sem pool para evitar incompatibilidades do pooler
    transacional com operações de sessão. A DSN nunca deve ser exposta ao cliente.
    """
    if value:
        return value
    for name in DSN_ENV_PRIORITY:
        candidate = os.getenv(name)
        if candidate and candidate != "[SENSITIVE]":
            return candidate
    raise RuntimeError(
        "Configure CAR_ACESSO_POSTGRES_DSN ou POSTGRES_URL_NON_POOLING/POSTGRES_URL."
    )


def dsn_configured() -> bool:
    return dsn_source_name() is not None


def dsn_connection_info(dsn: str | None = None) -> dict[str, Any]:
    """Retorna metadados não sensíveis da conexão (host, porta, sslmode, origem)."""
    raw = _dsn(dsn)
    _, info = _sanitize_dsn(raw)
    info["source_env"] = "explicit" if dsn else dsn_source_name()
    if not info["sslmode"] and not info["is_local"]:
        info["sslmode"] = "require (enforced)"
    return info


def connect(
    dsn: str | None = None,
    *,
    connect_timeout: int | None = None,
    statement_timeout_ms: int | None = None,
):
    if psycopg is None:
        raise RuntimeError("Instale o extra PostgreSQL: pip install -e '.[postgres]'") from _IMPORT_ERROR
    clean_dsn, info = _sanitize_dsn(_dsn(dsn))
    timeout = connect_timeout
    if timeout is None:
        timeout = int(os.getenv("CAR_ACESSO_POSTGRES_CONNECT_TIMEOUT", "15"))
    options = "-c search_path=public,extensions"
    if statement_timeout_ms is not None and statement_timeout_ms >= 0:
        options += f" -c statement_timeout={int(statement_timeout_ms)}"
    kwargs: dict[str, Any] = {
        "options": options,
        "prepare_threshold": None,
        "connect_timeout": timeout,
    }
    if not info["is_local"] and not info["sslmode"]:
        kwargs["sslmode"] = "require"
    try:
        return psycopg.connect(clean_dsn, **kwargs)
    except Exception as exc:
        safe_target = info.get("host") or "<desconhecido>"
        safe_port = info.get("port") or 5432
        raise RuntimeError(
            f"Falha ao conectar ao PostgreSQL em {safe_target}:{safe_port} ({type(exc).__name__})."
        ) from exc


def schema_ready(dsn: str | None = None) -> bool:
    """Verifica rapidamente sem DDL se as tabelas principais existem no esquema."""
    with connect(dsn, connect_timeout=5) as conn:
        row = conn.execute(
            "SELECT to_regclass('public.car_datasets') IS NOT NULL "
            "AND to_regclass('public.car_features') IS NOT NULL"
        ).fetchone()
        return bool(row and row[0])


def ensure_schema_if_missing(dsn: str | None = None) -> bool:
    """Inicializa esquema apenas se ausente; não bloqueia startup se já existente."""
    try:
        if schema_ready(dsn):
            return True
        initialize(dsn)
        return True
    except Exception:
        return False


def initialize(dsn: str | None = None) -> None:
    """Cria o esquema de armazenamento, staging de retomada e os índices necessários."""
    with connect(dsn) as conn:
        has_postgis = conn.execute(
            "SELECT 1 FROM pg_extension WHERE extname = 'postgis'"
        ).fetchone()
        if not has_postgis:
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
        conn.execute("""
            CREATE TABLE IF NOT EXISTS car_features_staging (
                migration_id TEXT NOT NULL,
                dataset_id TEXT NOT NULL,
                batch_index INTEGER NOT NULL,
                row_offset BIGINT NOT NULL,
                attributes JSONB NOT NULL,
                geom geometry(Geometry),
                source_srid INTEGER,
                PRIMARY KEY (migration_id, dataset_id, row_offset)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS car_migration_checkpoints (
                migration_id TEXT NOT NULL,
                dataset_id TEXT NOT NULL,
                file_sha256 TEXT,
                expected_rows BIGINT NOT NULL DEFAULT 0,
                committed_rows BIGINT NOT NULL DEFAULT 0,
                last_batch INTEGER NOT NULL DEFAULT -1,
                status TEXT NOT NULL DEFAULT 'Pendente',
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                PRIMARY KEY (migration_id, dataset_id)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_dataset_idx ON car_features (dataset_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_geom_gist ON car_features USING GIST (geom)")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_attributes_gin ON car_features USING GIN (attributes)")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_cod_imovel_idx ON car_features ((attributes ->> 'cod_imovel'))")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_dataset_cod_imovel_idx ON car_features (dataset_id, (attributes ->> 'cod_imovel'))")
        conn.execute("CREATE INDEX IF NOT EXISTS car_features_staging_batch_idx ON car_features_staging (migration_id, dataset_id, batch_index)")


def check_connection(dsn: str | None = None) -> dict[str, Any]:
    """Diagnostica conexão, TLS, PostGIS e permissões necessárias para migração."""
    info = dsn_connection_info(dsn)
    with connect(dsn) as conn:
        postgis_ver = conn.execute("SELECT PostGIS_Version()").fetchone()[0]
        pg_ver = conn.execute("SHOW server_version").fetchone()[0]
        current_user = conn.execute("SELECT current_user").fetchone()[0]
        can_create_public = conn.execute(
            "SELECT has_schema_privilege(current_user, 'public', 'CREATE')"
        ).fetchone()[0]
        ssl_active = None
        try:
            row = conn.execute(
                "SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
            ).fetchone()
            ssl_active = bool(row[0]) if row else None
        except Exception:
            ssl_active = None
        tables = conn.execute("""
            SELECT to_regclass('public.car_datasets') IS NOT NULL,
                   to_regclass('public.car_features') IS NOT NULL,
                   to_regclass('public.car_features_staging') IS NOT NULL
        """).fetchone()
    return {
        "ok": True,
        "host": info["host"],
        "port": info["port"],
        "dbname": info["dbname"],
        "source_env": info["source_env"],
        "is_local": info["is_local"],
        "sslmode": info["sslmode"],
        "ssl_active": ssl_active,
        "postgresql_version": pg_ver,
        "postgis_version": postgis_ver,
        "current_user": current_user,
        "can_create_public": bool(can_create_public),
        "tables": {
            "car_datasets": bool(tables[0]),
            "car_features": bool(tables[1]),
            "car_features_staging": bool(tables[2]),
        },
    }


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


def _normalize_wkb(value: Any) -> bytes | None:
    if value is None:
        return None
    if isinstance(value, memoryview):
        return value.tobytes()
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    raise TypeError("Geometria WKB deve ser bytes, bytearray, memoryview ou None.")


def _insert_batch(
    conn: Any,
    dataset_id: str,
    records: Iterable[tuple[dict[str, Any], bytes | None, int | None]],
    *,
    method: str = "copy",
) -> int:
    rows = list(records)
    if not rows:
        return 0
    if method not in {"copy", "executemany"}:
        raise ValueError(f"Método de inserção inválido: {method}")
    with conn.cursor() as cur:
        if method == "copy" and len(rows) > 5:
            cur.execute("""
                CREATE TEMP TABLE _car_batch_tmp (
                    attributes TEXT NOT NULL,
                    geom_wkb BYTEA,
                    source_srid INTEGER
                ) ON COMMIT DROP
            """)
            with cur.copy(
                "COPY _car_batch_tmp (attributes, geom_wkb, source_srid) FROM STDIN (FORMAT BINARY)"
            ) as copy:
                copy.set_types(["text", "bytea", "int4"])
                for attributes, wkb, srid in rows:
                    copy.write_row((
                        json.dumps(attributes, ensure_ascii=False, allow_nan=False),
                        _normalize_wkb(wkb),
                        int(srid) if srid is not None else None,
                    ))
            cur.execute("""
                INSERT INTO car_features (dataset_id, attributes, geom, source_srid)
                SELECT %s, attributes::jsonb,
                       CASE WHEN geom_wkb IS NULL THEN NULL ELSE ST_SetSRID(ST_GeomFromWKB(geom_wkb), COALESCE(source_srid, 0)) END,
                       source_srid
                FROM _car_batch_tmp
            """, (dataset_id,))
        else:
            params = [
                (
                    dataset_id,
                    Jsonb(attributes),
                    _normalize_wkb(wkb),
                    int(srid or 0),
                    int(srid) if srid is not None else None,
                )
                for attributes, wkb, srid in rows
            ]
            cur.executemany("""
                INSERT INTO car_features (dataset_id, attributes, geom, source_srid)
                VALUES (%s, %s, ST_SetSRID(ST_GeomFromWKB(%s::bytea), %s), %s)
            """, params)
    return len(rows)


def replace_dataset(
    metadata: dict[str, Any],
    batches: Iterable[Iterable[tuple[dict[str, Any], bytes | None, int | None]]],
    dsn: str | None = None,
    *,
    method: str = "copy",
) -> int:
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
            total += _insert_batch(conn, dataset_id, batch, method=method)
    return total


def get_remote_dataset_state(dataset_id: str, dsn: str | None = None) -> dict[str, Any]:
    """Consulta no banco remoto se o conjunto já está publicado e quantas linhas possui."""
    with connect(dsn) as conn:
        row = conn.execute(
            "SELECT metadata, imported_at FROM car_datasets WHERE dataset_id = %s",
            (dataset_id,),
        ).fetchone()
        count = conn.execute(
            "SELECT COUNT(*) FROM car_features WHERE dataset_id = %s",
            (dataset_id,),
        ).fetchone()[0]
    return {
        "dataset_id": dataset_id,
        "exists_in_catalog": row is not None,
        "metadata": row[0] if row else None,
        "imported_at": row[1].isoformat() if row and row[1] else None,
        "feature_count": int(count),
    }


def prepare_remote_staging(
    migration_id: str,
    dataset_id: str,
    *,
    file_sha256: str,
    expected_rows: int,
    dsn: str | None = None,
) -> dict[str, Any]:
    """Verifica e reconcilia a tabela de staging remota para retomada sem duplicação."""
    with connect(dsn) as conn:
        with conn.transaction():
            checkpoint = conn.execute(
                """
                SELECT file_sha256, expected_rows, committed_rows, last_batch, status
                FROM car_migration_checkpoints
                WHERE migration_id = %s AND dataset_id = %s
                """,
                (migration_id, dataset_id),
            ).fetchone()
            if checkpoint and (
                (checkpoint[0] and checkpoint[0] != file_sha256)
                or int(checkpoint[1]) != int(expected_rows)
            ):
                conn.execute(
                    "DELETE FROM car_features_staging WHERE migration_id = %s AND dataset_id = %s",
                    (migration_id, dataset_id),
                )

            stats = conn.execute(
                """
                SELECT COUNT(*), COALESCE(MIN(row_offset), -1),
                       COALESCE(MAX(row_offset), -1), COALESCE(MAX(batch_index), -1)
                FROM car_features_staging
                WHERE migration_id = %s AND dataset_id = %s
                """,
                (migration_id, dataset_id),
            ).fetchone()
            total_staged = int(stats[0])
            min_offset = int(stats[1])
            max_offset = int(stats[2])
            max_batch = int(stats[3])

            if total_staged > 0 and (min_offset != 0 or max_offset != total_staged - 1):
                gap_row = conn.execute(
                    """
                    WITH numbered AS (
                        SELECT row_offset, ROW_NUMBER() OVER (ORDER BY row_offset) - 1 AS expected_offset
                        FROM car_features_staging
                        WHERE migration_id = %s AND dataset_id = %s
                    )
                    SELECT COALESCE(MIN(expected_offset), -1)
                    FROM numbered
                    WHERE row_offset <> expected_offset
                    """,
                    (migration_id, dataset_id),
                ).fetchone()
                first_gap = int(gap_row[0]) if gap_row and gap_row[0] is not None else -1
                if first_gap >= 0:
                    conn.execute(
                        "DELETE FROM car_features_staging WHERE migration_id = %s AND dataset_id = %s AND row_offset >= %s",
                        (migration_id, dataset_id, first_gap),
                    )
                    stats = conn.execute(
                        """
                        SELECT COUNT(*), COALESCE(MAX(batch_index), -1)
                        FROM car_features_staging
                        WHERE migration_id = %s AND dataset_id = %s
                        """,
                        (migration_id, dataset_id),
                    ).fetchone()
                    total_staged = int(stats[0])
                    max_batch = int(stats[1])

            conn.execute(
                """
                INSERT INTO car_migration_checkpoints
                    (migration_id, dataset_id, file_sha256, expected_rows, committed_rows, last_batch, status, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, now())
                ON CONFLICT (migration_id, dataset_id) DO UPDATE SET
                    file_sha256 = EXCLUDED.file_sha256,
                    expected_rows = EXCLUDED.expected_rows,
                    committed_rows = EXCLUDED.committed_rows,
                    last_batch = EXCLUDED.last_batch,
                    status = CASE WHEN car_migration_checkpoints.status = 'Concluída' AND EXCLUDED.committed_rows = 0 THEN 'Pendente' ELSE car_migration_checkpoints.status END,
                    updated_at = now()
                """,
                (migration_id, dataset_id, file_sha256, expected_rows, total_staged, max_batch, "Em transferência" if total_staged else "Pendente"),
            )

    return {
        "migration_id": migration_id,
        "dataset_id": dataset_id,
        "contiguous_rows": total_staged,
        "last_batch": max_batch,
    }


def upload_staging_batch(
    migration_id: str,
    dataset_id: str,
    batch_index: int,
    records: list[tuple[int, dict[str, Any], bytes | None, int | None]],
    *,
    method: str = "copy",
    dsn: str | None = None,
    conn: Any | None = None,
    file_sha256: str | None = None,
    expected_rows: int | None = None,
) -> int:
    """Grava um lote idempotente em car_features_staging e confirma o checkpoint."""
    if not records:
        return 0
    if method not in {"copy", "executemany"}:
        raise ValueError(f"Método de transferência inválido: {method}")

    def _run(active_conn: Any) -> int:
        with active_conn.transaction():
            with active_conn.cursor() as cur:
                if method == "copy":
                    cur.execute("""
                        CREATE TEMP TABLE _car_stage_tmp (
                            row_offset BIGINT NOT NULL,
                            attributes TEXT NOT NULL,
                            geom_wkb BYTEA,
                            source_srid INTEGER
                        ) ON COMMIT DROP
                    """)
                    with cur.copy(
                        "COPY _car_stage_tmp (row_offset, attributes, geom_wkb, source_srid) FROM STDIN (FORMAT BINARY)"
                    ) as copy:
                        copy.set_types(["int8", "text", "bytea", "int4"])
                        for row_offset, attributes, wkb, srid in records:
                            copy.write_row((
                                int(row_offset),
                                json.dumps(attributes, ensure_ascii=False, allow_nan=False),
                                _normalize_wkb(wkb),
                                int(srid) if srid is not None else None,
                            ))
                    cur.execute(
                        """
                        INSERT INTO car_features_staging
                            (migration_id, dataset_id, batch_index, row_offset, attributes, geom, source_srid)
                        SELECT %s, %s, %s, row_offset, attributes::jsonb,
                               CASE WHEN geom_wkb IS NULL THEN NULL ELSE ST_SetSRID(ST_GeomFromWKB(geom_wkb), COALESCE(source_srid, 0)) END,
                               source_srid
                        FROM _car_stage_tmp
                        ON CONFLICT (migration_id, dataset_id, row_offset) DO NOTHING
                        """,
                        (migration_id, dataset_id, batch_index),
                    )
                else:
                    if Jsonb is None:
                        raise RuntimeError("Instale o extra PostgreSQL: pip install -e '.[postgres]'")
                    cur.executemany(
                        """
                        INSERT INTO car_features_staging
                            (migration_id, dataset_id, batch_index, row_offset, attributes, geom, source_srid)
                        VALUES (%s, %s, %s, %s, %s, ST_SetSRID(ST_GeomFromWKB(%s::bytea), %s), %s)
                        ON CONFLICT (migration_id, dataset_id, row_offset) DO NOTHING
                        """,
                        [
                            (
                                migration_id,
                                dataset_id,
                                batch_index,
                                int(row_offset),
                                Jsonb(attributes),
                                _normalize_wkb(wkb),
                                int(srid or 0),
                                int(srid) if srid is not None else None,
                            )
                            for row_offset, attributes, wkb, srid in records
                        ],
                    )
                committed_max = max(int(item[0]) for item in records) + 1
                cur.execute(
                    """
                    INSERT INTO car_migration_checkpoints
                        (migration_id, dataset_id, file_sha256, expected_rows, committed_rows, last_batch, status, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'Em transferência', now())
                    ON CONFLICT (migration_id, dataset_id) DO UPDATE SET
                        file_sha256 = COALESCE(EXCLUDED.file_sha256, car_migration_checkpoints.file_sha256),
                        expected_rows = COALESCE(NULLIF(EXCLUDED.expected_rows, 0), car_migration_checkpoints.expected_rows),
                        committed_rows = GREATEST(car_migration_checkpoints.committed_rows, EXCLUDED.committed_rows),
                        last_batch = GREATEST(car_migration_checkpoints.last_batch, EXCLUDED.last_batch),
                        status = 'Em transferência',
                        updated_at = now()
                    """,
                    (migration_id, dataset_id, file_sha256, expected_rows or 0, committed_max, batch_index),
                )
        return len(records)

    if conn is not None:
        return _run(conn)
    with connect(dsn) as managed:
        return _run(managed)


def publish_staged_dataset(
    migration_id: str,
    metadata: dict[str, Any],
    *,
    dsn: str | None = None,
    analyze: bool = True,
) -> dict[str, Any]:
    """Publica atomicamente o conjunto preparado em staging para as tabelas oficiais."""
    import time

    dataset_id = str(metadata["dataset_id"])
    expected_rows = int(metadata["row_count"])
    if Jsonb is None:
        raise RuntimeError("Instale o extra PostgreSQL: pip install -e '.[postgres]'")
    t_pub_start = time.perf_counter()
    with connect(dsn, statement_timeout_ms=0) as conn:
        with conn.transaction():
            staged_count = conn.execute(
                "SELECT COUNT(*) FROM car_features_staging WHERE migration_id = %s AND dataset_id = %s",
                (migration_id, dataset_id),
            ).fetchone()[0]
            if int(staged_count) != expected_rows:
                raise RuntimeError(
                    f"{dataset_id}: staging possui {staged_count} registros, esperado {expected_rows}. "
                    "Publicação cancelada para preservar a versão anterior."
                )
            conn.execute(
                """
                INSERT INTO car_datasets (dataset_id, metadata)
                VALUES (%s, %s)
                ON CONFLICT (dataset_id) DO UPDATE SET metadata = EXCLUDED.metadata, imported_at = now()
                """,
                (dataset_id, Jsonb(metadata)),
            )
            conn.execute("DELETE FROM car_features WHERE dataset_id = %s", (dataset_id,))
            conn.execute(
                """
                INSERT INTO car_features (dataset_id, attributes, geom, source_srid)
                SELECT dataset_id, attributes, geom, source_srid
                FROM car_features_staging
                WHERE migration_id = %s AND dataset_id = %s
                ORDER BY row_offset
                """,
                (migration_id, dataset_id),
            )
            published_count = conn.execute(
                "SELECT COUNT(*) FROM car_features WHERE dataset_id = %s",
                (dataset_id,),
            ).fetchone()[0]
            if int(published_count) != expected_rows:
                raise RuntimeError(
                    f"{dataset_id}: publicação resultou em {published_count} registros, esperado {expected_rows}."
                )
            conn.execute(
                "DELETE FROM car_features_staging WHERE migration_id = %s AND dataset_id = %s",
                (migration_id, dataset_id),
            )
            conn.execute(
                """
                UPDATE car_migration_checkpoints
                SET committed_rows = %s, status = 'Concluída', updated_at = now()
                WHERE migration_id = %s AND dataset_id = %s
                """,
                (expected_rows, migration_id, dataset_id),
            )
    publish_seconds = time.perf_counter() - t_pub_start
    analyze_seconds = 0.0
    if analyze:
        t_an = time.perf_counter()
        with connect(dsn, statement_timeout_ms=0) as conn:
            conn.execute("ANALYZE car_datasets")
            conn.execute("ANALYZE car_features")
        analyze_seconds = time.perf_counter() - t_an
    return {
        "dataset_id": dataset_id,
        "rows_published": int(published_count),
        "publish_seconds": round(publish_seconds, 4),
        "analyze_seconds": round(analyze_seconds, 4),
    }


def purge_staging(migration_id: str, dataset_id: str | None = None, dsn: str | None = None) -> int:
    with connect(dsn) as conn:
        with conn.cursor() as cur:
            if dataset_id:
                cur.execute(
                    "DELETE FROM car_features_staging WHERE migration_id = %s AND dataset_id = %s",
                    (migration_id, dataset_id),
                )
            else:
                cur.execute(
                    "DELETE FROM car_features_staging WHERE migration_id = %s",
                    (migration_id,),
                )
            return int(cur.rowcount or 0)


def verify_dataset_integrity(
    metadata: dict[str, Any],
    *,
    dsn: str | None = None,
) -> dict[str, Any]:
    """Valida contagem, catálogo, atributos e integridade espacial no PostGIS remoto."""
    dataset_id = str(metadata["dataset_id"])
    expected_rows = int(metadata["row_count"])
    has_geom = bool(metadata.get("geometry_column"))
    expected_srid = metadata.get("srs_id")
    expected_cols = [
        item["name"]
        for item in (metadata.get("columns") or [])
        if isinstance(item, dict)
        and isinstance(item.get("name"), str)
        and item["name"] != metadata.get("geometry_column")
        and not item["name"].startswith("__bbox_")
        and item.get("type") != "BLOB"
    ]
    issues: list[str] = []
    with connect(dsn) as conn:
        cat_row = conn.execute(
            "SELECT metadata, imported_at FROM car_datasets WHERE dataset_id = %s",
            (dataset_id,),
        ).fetchone()
        if not cat_row:
            return {"dataset_id": dataset_id, "passed": False, "issues": ["Ausente no catálogo car_datasets."]}
        cat_meta = cat_row[0]
        row_stats = conn.execute(
            """
            SELECT COUNT(*),
                   COUNT(geom),
                   COUNT(*) FILTER (WHERE geom IS NULL),
                   COUNT(*) FILTER (WHERE geom IS NOT NULL AND NOT ST_IsValid(geom)),
                   MIN(source_srid),
                   MAX(source_srid),
                   MIN(ST_SRID(geom)) FILTER (WHERE geom IS NOT NULL),
                   MAX(ST_SRID(geom)) FILTER (WHERE geom IS NOT NULL),
                   ARRAY_AGG(DISTINCT GeometryType(geom)) FILTER (WHERE geom IS NOT NULL)
            FROM car_features
            WHERE dataset_id = %s
            """,
            (dataset_id,),
        ).fetchone()
        imported_rows = int(row_stats[0])
        geom_non_null = int(row_stats[1])
        geom_null = int(row_stats[2])
        geom_invalid = int(row_stats[3])
        min_srid = row_stats[4]
        max_srid = row_stats[5]
        geom_srid_min = row_stats[6]
        geom_srid_max = row_stats[7]
        geom_types = row_stats[8] or []

        sample_keys_row = conn.execute(
            """
            SELECT ARRAY(SELECT jsonb_object_keys(attributes) ORDER BY 1)
            FROM car_features
            WHERE dataset_id = %s
            LIMIT 1
            """,
            (dataset_id,),
        ).fetchone()
        sample_keys = set(sample_keys_row[0]) if sample_keys_row and sample_keys_row[0] else set()
        missing_cols = [c for c in expected_cols if c not in sample_keys] if expected_rows > 0 else []

        indexes = {
            r[0]
            for r in conn.execute(
                "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'car_features'"
            ).fetchall()
        }
        gist_present = "car_features_geom_gist" in indexes

        bbox_extent = None
        spatial_query_count = None
        if has_geom and geom_non_null > 0:
            ext = conn.execute(
                """
                SELECT ST_XMin(ext), ST_YMin(ext), ST_XMax(ext), ST_YMax(ext)
                FROM (
                    SELECT ST_Extent(
                        CASE WHEN source_srid = 4326 THEN geom ELSE ST_Transform(geom, 4326) END
                    ) AS ext
                    FROM car_features
                    WHERE dataset_id = %s AND geom IS NOT NULL AND source_srid > 0
                ) s
                """,
                (dataset_id,),
            ).fetchone()
            if ext and ext[0] is not None:
                bbox_extent = [float(ext[0]), float(ext[1]), float(ext[2]), float(ext[3])]
                eps = 1e-6
                spatial_query_count = int(
                    conn.execute(
                        """
                        SELECT COUNT(*)
                        FROM car_features
                        WHERE dataset_id = %s
                          AND geom IS NOT NULL
                          AND source_srid = %s
                          AND ST_Intersects(
                              geom,
                              CASE WHEN %s = 4326
                                   THEN ST_MakeEnvelope(%s, %s, %s, %s, 4326)
                                   ELSE ST_Transform(ST_MakeEnvelope(%s, %s, %s, %s, 4326), %s)
                              END
                          )
                        """,
                        (
                            dataset_id,
                            int(expected_srid or 4326),
                            int(expected_srid or 4326),
                            bbox_extent[0] - eps, bbox_extent[1] - eps,
                            bbox_extent[2] + eps, bbox_extent[3] + eps,
                            bbox_extent[0] - eps, bbox_extent[1] - eps,
                            bbox_extent[2] + eps, bbox_extent[3] + eps,
                            int(expected_srid or 4326),
                        ),
                    ).fetchone()[0]
                )
                if spatial_query_count < geom_non_null:
                    issues.append(
                        f"Consulta espacial cobriu {spatial_query_count} de {geom_non_null} geometrias."
                    )

        cod_imovel_test = None
        if "cod_imovel" in expected_cols and imported_rows > 0:
            first_code = conn.execute(
                "SELECT attributes ->> 'cod_imovel' FROM car_features WHERE dataset_id = %s AND attributes ? 'cod_imovel' LIMIT 1",
                (dataset_id,),
            ).fetchone()
            if first_code and first_code[0]:
                hits = conn.execute(
                    "SELECT COUNT(*) FROM car_features WHERE dataset_id = %s AND (attributes ->> 'cod_imovel') = %s",
                    (dataset_id, first_code[0]),
                ).fetchone()[0]
                cod_imovel_test = {"sample": first_code[0], "matches": int(hits)}
                if hits < 1:
                    issues.append("Consulta por cod_imovel de amostra não retornou resultados.")

    if imported_rows != expected_rows:
        issues.append(f"Divergência de contagem: PostGIS={imported_rows}, esperado={expected_rows}.")
    if int(cat_meta.get("row_count", -1)) != expected_rows:
        issues.append(f"Metadado row_count divergente no catálogo: {cat_meta.get('row_count')} != {expected_rows}.")
    if metadata.get("sha256") and cat_meta.get("sha256") != metadata.get("sha256"):
        issues.append("SHA-256 no catálogo diverge da origem.")
    if missing_cols:
        issues.append(f"Colunas ausentes nos atributos: {', '.join(missing_cols)}")
    if has_geom:
        if geom_non_null == 0 and expected_rows > 0:
            issues.append("Nenhuma geometria não nula encontrada para camada espacial.")
        if expected_srid and (geom_srid_min != expected_srid or geom_srid_max != expected_srid):
            issues.append(f"SRID das geometrias divergente: obtido {geom_srid_min}..{geom_srid_max}, esperado {expected_srid}.")
        if not gist_present:
            issues.append("Índice GiST car_features_geom_gist ausente.")
    return {
        "dataset_id": dataset_id,
        "passed": len(issues) == 0,
        "issues": issues,
        "expected_rows": expected_rows,
        "imported_rows": imported_rows,
        "has_geometry": has_geom,
        "geom_non_null": geom_non_null,
        "geom_null": geom_null,
        "geom_invalid": geom_invalid,
        "source_srid_range": [min_srid, max_srid],
        "geom_srid_range": [geom_srid_min, geom_srid_max],
        "geometry_types": geom_types,
        "gist_index_present": gist_present,
        "bbox_extent_4326": bbox_extent,
        "spatial_query_count": spatial_query_count,
        "cod_imovel_test": cod_imovel_test,
        "imported_at": cat_row[1].isoformat() if cat_row[1] else None,
    }


def query_features(
    dataset_id: str,
    *,
    filters: dict[str, Any] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    srid: int | None = None,
    limit: int = 100,
    offset: int = 0,
    dsn: str | None = None,
    include_geometry: bool = True,
    target_srid: int | None = None,
) -> dict[str, Any]:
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
        if isinstance(value, dict):
            if set(value) != {"$ilike"} or not isinstance(value["$ilike"], str) or len(value["$ilike"]) > 256:
                raise ValueError(f"Operador de filtro inválido para {key}.")
            clauses.append("(attributes ->> %s) ILIKE %s")
            params.extend([key, value["$ilike"]])
        elif isinstance(value, list):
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

    with connect(dsn) as conn:
        if bbox is not None:
            min_x, min_y, max_x, max_y = bbox
            if target_srid and target_srid > 0:
                srids = [int(target_srid)]
            else:
                srids = [
                    int(r[0])
                    for r in conn.execute(
                        "SELECT DISTINCT source_srid FROM car_features WHERE dataset_id = %s AND geom IS NOT NULL AND source_srid > 0",
                        (dataset_id,),
                    ).fetchall()
                ]
            if not srids:
                clauses.append("FALSE")
            elif len(srids) == 1:
                ds_srid = srids[0]
                if ds_srid == srid:
                    clauses.append(
                        "geom IS NOT NULL AND source_srid = %s AND ST_Intersects(geom, ST_MakeEnvelope(%s, %s, %s, %s, %s))"
                    )
                    params.extend([ds_srid, min_x, min_y, max_x, max_y, srid])
                else:
                    clauses.append(
                        "geom IS NOT NULL AND source_srid = %s AND ST_Intersects(geom, ST_Transform(ST_MakeEnvelope(%s, %s, %s, %s, %s), %s))"
                    )
                    params.extend([ds_srid, min_x, min_y, max_x, max_y, srid, ds_srid])
            else:
                srid_or = []
                for ds_srid in srids:
                    if ds_srid == srid:
                        srid_or.append(
                            "(source_srid = %s AND ST_Intersects(geom, ST_MakeEnvelope(%s, %s, %s, %s, %s)))"
                        )
                        params.extend([ds_srid, min_x, min_y, max_x, max_y, srid])
                    else:
                        srid_or.append(
                            "(source_srid = %s AND ST_Intersects(geom, ST_Transform(ST_MakeEnvelope(%s, %s, %s, %s, %s), %s)))"
                        )
                        params.extend([ds_srid, min_x, min_y, max_x, max_y, srid, ds_srid])
                clauses.append("geom IS NOT NULL AND (" + " OR ".join(srid_or) + ")")

        where = " AND ".join(clauses)
        total = conn.execute(f"SELECT COUNT(*) FROM car_features WHERE {where}", params).fetchone()[0]
        if include_geometry:
            geom_expr = (
                "CASE WHEN geom IS NULL OR source_srid IS NULL OR source_srid <= 0 THEN NULL "
                "WHEN source_srid = 4326 THEN ST_AsGeoJSON(geom)::jsonb "
                "ELSE ST_AsGeoJSON(ST_Transform(geom, 4326))::jsonb END"
            )
        else:
            geom_expr = "NULL"
        rows = conn.execute(
            f"""
            SELECT attributes, {geom_expr}
            FROM car_features WHERE {where} ORDER BY feature_id LIMIT %s OFFSET %s
            """,
            [*params, limit, offset],
        ).fetchall()
    return {
        "dataset_id": dataset_id,
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "records": [{"properties": row[0], "geometry": row[1]} for row in rows],
    }


def query_app_theme_index(
    dataset_id: str,
    municipality: str,
    *,
    max_codes: int = 10000,
    dsn: str | None = None,
) -> dict[str, Any]:
    """Indexa APP por código CAR no PostGIS sem serializar as geometrias."""
    if not dataset_id or len(dataset_id) > 128:
        raise ValueError("Identificador de conjunto inválido.")
    if not isinstance(municipality, str) or not municipality.strip() or len(municipality) > 256:
        raise ValueError("Município inválido.")
    if not 1 <= max_codes <= 10000:
        raise ValueError("Limite de códigos APP inválido.")

    with connect(dsn) as conn:
        rows = conn.execute(
            """
            WITH filtered AS (
                SELECT
                    NULLIF(BTRIM(attributes ->> 'cod_imovel'), '') AS cod_imovel,
                    attributes ->> 'municipio' AS municipio,
                    attributes ->> 'nom_tema' AS theme
                FROM car_features
                WHERE dataset_id = %s
                  AND (attributes ->> 'municipio') ILIKE %s
            ),
            stats AS (
                SELECT
                    COUNT(*)::bigint AS total_rows,
                    COUNT(DISTINCT cod_imovel)::bigint AS distinct_codes
                FROM filtered
                WHERE cod_imovel IS NOT NULL
            ),
            grouped AS (
                SELECT
                    cod_imovel,
                    MAX(municipio) AS municipio,
                    COUNT(*)::bigint AS feature_count,
                    COALESCE(
                        ARRAY_AGG(DISTINCT theme ORDER BY theme) FILTER (WHERE theme IS NOT NULL),
                        ARRAY[]::text[]
                    ) AS themes
                FROM filtered
                WHERE cod_imovel IS NOT NULL
                GROUP BY cod_imovel
                ORDER BY cod_imovel
                LIMIT %s
            )
            SELECT
                stats.total_rows,
                stats.distinct_codes,
                grouped.cod_imovel,
                grouped.municipio,
                grouped.feature_count,
                grouped.themes
            FROM stats
            LEFT JOIN grouped ON TRUE
            ORDER BY grouped.cod_imovel
            """,
            (dataset_id, municipality.strip(), max_codes + 1),
        ).fetchall()

    total_rows = int(rows[0][0]) if rows else 0
    distinct_codes = int(rows[0][1]) if rows else 0
    profiles = [
        {
            "cod_imovel": row[2],
            "municipio": row[3],
            "feature_count": int(row[4]),
            "themes": list(row[5] or []),
        }
        for row in rows
        if row[2]
    ]
    truncated = distinct_codes > max_codes or len(profiles) > max_codes
    return {
        "dataset_id": dataset_id,
        "total_rows": total_rows,
        "distinct_codes": distinct_codes,
        "profiles": profiles[:max_codes],
        "complete": not truncated and len(profiles) == distinct_codes,
        "truncated": truncated,
    }


def query_related(
    cod_imovel: str,
    dataset_ids: list[str],
    *,
    limit_per_dataset: int = 100,
    dsn: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Consulta o mesmo cod_imovel em múltiplos conjuntos em uma única ida ao banco."""
    if not dataset_ids:
        return {}
    if not 1 <= limit_per_dataset <= 500:
        raise ValueError("Limite por conjunto fora dos parâmetros permitidos.")
    grouped: dict[str, dict[str, Any]] = {}
    with connect(dsn) as conn:
        rows = conn.execute(
            """
            WITH matched AS (
                SELECT dataset_id, attributes, feature_id,
                       COUNT(*) OVER (PARTITION BY dataset_id) AS total_in_dataset,
                       ROW_NUMBER() OVER (PARTITION BY dataset_id ORDER BY feature_id) AS rn
                FROM car_features
                WHERE dataset_id = ANY(%s)
                  AND (attributes ->> 'cod_imovel') = %s
            )
            SELECT dataset_id, attributes, total_in_dataset
            FROM matched
            WHERE rn <= %s
            ORDER BY dataset_id, feature_id
            """,
            (dataset_ids, cod_imovel, limit_per_dataset),
        ).fetchall()
    for ds_id, attrs, total_in_ds in rows:
        bucket = grouped.setdefault(ds_id, {"total": int(total_in_ds), "records": []})
        bucket["records"].append(attrs)
    return grouped
