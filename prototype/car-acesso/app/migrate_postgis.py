"""Prepara arquivos CAR em DuckDB local e migra para PostgreSQL/PostGIS com retomada.

Uso:
  python -m app.migrate_postgis --check-connection
  python -m app.migrate_postgis --prepare-only
  python -m app.migrate_postgis --batch-size 500 --method copy
  python -m app.migrate_postgis --resume
  python -m app.migrate_postgis --verify-only

Cada conjunto é transferido para uma tabela de staging remota em lotes
transacionais e publicado atomicamente no catálogo oficial ao concluir.
"""
from __future__ import annotations

import argparse
import base64
import json
import math
import os
import signal
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import app.db as app_db
from app.db import connect as duckdb_connect, initialize as initialize_duckdb, list_metadata
from app.ingest import ingest_csv, ingest_gpkg
from app.migration_progress import (
    CAMPINAS_DATA_VERSION,
    CAMPINAS_MANIFEST,
    DEFAULT_CAR_LICENSE,
    DEFAULT_CAR_SOURCE,
    DEFAULT_CAR_URL,
    MigrationProgressStore,
    download_file_verified,
    expected_campinas_datasets,
    utc_now_iso,
    verify_local_file,
)
from app.postgis import (
    _gpkg_wkb,
    check_connection,
    connect as postgis_connect,
    dsn_connection_info,
    get_remote_dataset_state,
    initialize as initialize_postgis,
    load_local_env,
    prepare_remote_staging,
    publish_staged_dataset,
    redact_dsn,
    replace_dataset,
    verify_dataset_integrity,
)

DEFAULT_MAX_BATCH_BYTES = 8 * 1024 * 1024
EXIT_INTERRUPTED = 130


class MigrationInterrupted(Exception):
    """Sinaliza interrupção controlada após concluir o lote corrente."""


class _InterruptGuard:
    def __init__(self) -> None:
        self.stop_requested = False
        self._prev_sigint = None
        self._prev_sigterm = None

    def __enter__(self) -> "_InterruptGuard":
        def _handler(_signum: int, _frame: Any) -> None:
            self.stop_requested = True

        self._prev_sigint = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, _handler)
        if hasattr(signal, "SIGTERM"):
            try:
                self._prev_sigterm = signal.getsignal(signal.SIGTERM)
                signal.signal(signal.SIGTERM, _handler)
            except (ValueError, OSError):
                self._prev_sigterm = None
        return self

    def __exit__(self, *_args: Any) -> None:
        if self._prev_sigint is not None:
            signal.signal(signal.SIGINT, self._prev_sigint)
        if self._prev_sigterm is not None and hasattr(signal, "SIGTERM"):
            try:
                signal.signal(signal.SIGTERM, self._prev_sigterm)
            except (ValueError, OSError):
                pass


def _json_safe(value: Any) -> Any:
    if isinstance(value, memoryview):
        return {"encoding": "base64", "value": base64.b64encode(value.tobytes()).decode("ascii")}
    if isinstance(value, (bytes, bytearray)):
        return {"encoding": "base64", "value": base64.b64encode(bytes(value)).decode("ascii")}
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, str):
        return value.replace("\x00", "") if "\x00" in value else value
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    text = str(value)
    return text.replace("\x00", "") if "\x00" in text else text


def _dataset_rows(
    metadata: dict[str, Any],
    batch_size: int = 1000,
) -> Iterator[list[tuple[dict[str, Any], bytes | None, int | None]]]:
    """Iterador legado de lotes (atributos, wkb, srid) usado por replace_dataset."""
    for _, staged_batch in _dataset_staged_batches(metadata, batch_size=batch_size, start_offset=0):
        yield [(attrs, wkb, srid) for _, attrs, wkb, srid in staged_batch]


def _estimate_record_bytes(attrs: dict[str, Any], wkb: bytes | None) -> int:
    size = len(wkb) if wkb else 0
    for k, v in attrs.items():
        size += len(str(k)) + (len(str(v)) if v is not None else 4) + 6
    return size


def _dataset_staged_batches(
    metadata: dict[str, Any],
    batch_size: int = 500,
    *,
    start_offset: int = 0,
    start_batch_index: int = 0,
    max_batch_bytes: int = DEFAULT_MAX_BATCH_BYTES,
) -> Iterator[tuple[int, list[tuple[int, dict[str, Any], bytes | None, int | None]]]]:
    """Itera registros determinísticos no DuckDB a partir de start_offset com controle de memória."""
    table = '"' + metadata["table_name"].replace('"', '""') + '"'
    geometry_column = metadata.get("geometry_column")
    srid = metadata.get("srs_id")
    fetch_size = min(max(batch_size, 1), 2000)

    with duckdb_connect() as source:
        columns = [row[0] for row in source.execute(f"DESCRIBE {table}").fetchall()]
        indexes = {name: index for index, name in enumerate(columns)}
        cursor = source.execute(
            f"SELECT * FROM {table} ORDER BY rowid LIMIT 9223372036854775807 OFFSET ?",
            [int(start_offset)],
        )
        row_offset = int(start_offset)
        batch_index = int(start_batch_index)
        pending: list[tuple[int, dict[str, Any], bytes | None, int | None]] = []
        pending_bytes = 0

        while rows := cursor.fetchmany(fetch_size):
            for row in rows:
                geometry = _gpkg_wkb(row[indexes[geometry_column]]) if geometry_column else None
                attrs = {
                    name: _json_safe(value)
                    for name, value in zip(columns, row)
                    if name != geometry_column and not name.startswith("__bbox_")
                }
                rec_srid = int(srid) if geometry and srid else None
                rec_bytes = _estimate_record_bytes(attrs, geometry)
                if pending and (len(pending) >= batch_size or pending_bytes + rec_bytes > max_batch_bytes):
                    yield batch_index, pending
                    batch_index += 1
                    pending = []
                    pending_bytes = 0
                pending.append((row_offset, attrs, geometry, rec_srid))
                pending_bytes += rec_bytes
                row_offset += 1

        if pending:
            yield batch_index, pending


def _project_root(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).resolve()
    return Path(__file__).resolve().parents[1]


def _default_state_path(project_root: Path) -> Path:
    env_val = os.getenv("CAR_ACESSO_MIGRATION_STATE_PATH")
    if env_val:
        return Path(env_val)
    return project_root / "data" / "migration_state.json"


def _emit_event(
    event: dict[str, Any],
    *,
    json_progress: bool = False,
    callback: Callable[[dict[str, Any]], None] | None = None,
) -> None:
    if callback:
        callback(event)
    if json_progress:
        print(json.dumps(event, ensure_ascii=False), flush=True)


def prepare_campinas_sources(
    project_root: Path,
    *,
    progress_store: MigrationProgressStore | None = None,
    verify_only: bool = False,
    json_progress: bool = False,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Valida todos os CSVs e GeoPackages de Campinas, baixando ausentes com SHA-256."""
    t0 = time.perf_counter()
    results: dict[str, Any] = {}
    for index, spec in enumerate(CAMPINAS_MANIFEST, start=1):
        target = project_root / spec.relative_path
        check = verify_local_file(
            target, expected_size=spec.size_bytes, expected_sha256=spec.sha256
        )
        if not check["ok"]:
            if verify_only:
                raise RuntimeError(
                    f"Arquivo inválido ou ausente ({spec.file_name}): {check['reason']}"
                )
            info = download_file_verified(
                spec.download_url,
                target,
                expected_size=spec.size_bytes,
                expected_sha256=spec.sha256,
            )
        else:
            info = {
                **check,
                "url": spec.download_url,
                "downloaded": False,
                "resumed": False,
                "attempts": 0,
                "verified_at": utc_now_iso(),
            }

        file_record = {
            "file_name": spec.file_name,
            "relative_path": spec.relative_path,
            "kind": spec.kind,
            "size_bytes": info["size_bytes"],
            "sha256": info["sha256"],
            "source_url": spec.download_url,
            "source_version": CAMPINAS_DATA_VERSION,
            "downloaded": bool(info.get("downloaded", False)),
            "resumed": bool(info.get("resumed", False)),
            "verified_at": info.get("verified_at"),
        }
        results[spec.file_name] = file_record
        if progress_store:
            progress_store.record_file(spec.file_name, file_record)
        _emit_event(
            {
                "event": "file_verified",
                "index": index,
                "total_files": len(CAMPINAS_MANIFEST),
                "file_name": spec.file_name,
                "size_bytes": info["size_bytes"],
                "sha256": info["sha256"],
                "downloaded": file_record["downloaded"],
            },
            json_progress=json_progress,
            callback=progress_cb,
        )

    duration = round(time.perf_counter() - t0, 4)
    if progress_store:
        progress_store.add_timing("download_seconds", duration)
    return {"files": results, "duration_seconds": duration}


def _duckdb_datasets_map() -> dict[str, dict[str, Any]]:
    initialize_duckdb()
    items = list_metadata()
    return {item["dataset_id"]: item for item in items}


def _duckdb_table_row_count(table_name: str) -> int | None:
    quoted = '"' + table_name.replace('"', '""') + '"'
    with duckdb_connect() as con:
        exists = con.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?",
            [table_name],
        ).fetchone()[0]
        if not exists:
            return None
        return int(con.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])


def prepare_duckdb_campinas(
    project_root: Path,
    *,
    force: bool = False,
    progress_store: MigrationProgressStore | None = None,
    json_progress: bool = False,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Importa os arquivos verificados de Campinas para DuckDB local sem reimportar inalterados."""
    t0 = time.perf_counter()
    initialize_duckdb()
    existing = _duckdb_datasets_map()
    ingested_files: list[str] = []
    skipped_files: list[str] = []

    for index, spec in enumerate(CAMPINAS_MANIFEST, start=1):
        path = project_root / spec.relative_path
        check = verify_local_file(
            path, expected_size=spec.size_bytes, expected_sha256=spec.sha256
        )
        if not check["ok"]:
            raise RuntimeError(
                f"Recusando importação de arquivo incompleto ou corrompido ({spec.file_name}): {check['reason']}"
            )

        up_to_date = not force
        if up_to_date:
            for ds_id, expected_count in spec.expected_datasets.items():
                meta = existing.get(ds_id)
                if not meta:
                    up_to_date = False
                    break
                if (
                    meta.get("sha256") != spec.sha256
                    or meta.get("file_size_bytes") != spec.size_bytes
                    or meta.get("source_version") != CAMPINAS_DATA_VERSION
                    or int(meta.get("row_count", -1)) != expected_count
                ):
                    up_to_date = False
                    break
                actual_count = _duckdb_table_row_count(meta["table_name"])
                if actual_count != expected_count:
                    up_to_date = False
                    break

        if up_to_date:
            skipped_files.append(spec.file_name)
        else:
            if spec.kind == "csv":
                ingest_csv(
                    path,
                    source_name=DEFAULT_CAR_SOURCE,
                    source_url=DEFAULT_CAR_URL,
                    source_license=DEFAULT_CAR_LICENSE,
                    source_version=CAMPINAS_DATA_VERSION,
                )
            else:
                ingest_gpkg(
                    path,
                    source_name=DEFAULT_CAR_SOURCE,
                    source_url=DEFAULT_CAR_URL,
                    source_license=DEFAULT_CAR_LICENSE,
                    source_version=CAMPINAS_DATA_VERSION,
                )
            ingested_files.append(spec.file_name)

        _emit_event(
            {
                "event": "duckdb_prepared",
                "index": index,
                "total_files": len(CAMPINAS_MANIFEST),
                "file_name": spec.file_name,
                "skipped": up_to_date,
            },
            json_progress=json_progress,
            callback=progress_cb,
        )

    final_map = _duckdb_datasets_map()
    expected_map = expected_campinas_datasets()
    missing = [ds for ds in expected_map if ds not in final_map]
    if missing:
        raise RuntimeError(f"Conjuntos esperados ausentes no DuckDB: {', '.join(missing)}")
    for ds, exp_rows in expected_map.items():
        actual = _duckdb_table_row_count(final_map[ds]["table_name"])
        if actual != exp_rows:
            raise RuntimeError(
                f"Contagem DuckDB divergente para {ds}: tabela={actual}, esperado={exp_rows}"
            )

    duration = round(time.perf_counter() - t0, 4)
    if progress_store:
        progress_store.add_timing("prepare_seconds", duration)
    return {
        "datasets_count": len(expected_map),
        "ingested_files": ingested_files,
        "skipped_files": skipped_files,
        "duration_seconds": duration,
    }


def _load_duckdb_datasets(dataset_filter: str | None = None) -> list[dict[str, Any]]:
    initialize_duckdb()
    with duckdb_connect() as source:
        rows = source.execute(
            """
            SELECT dataset_id, table_name, dataset_type, source_name, source_url,
                   source_license, source_version, captured_at, row_count,
                   columns_json, notes, file_name, file_size_bytes, sha256,
                   geometry_column, geometry_type, srs_id, coverage_json
            FROM dataset_metadata ORDER BY dataset_id
            """
        ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        if dataset_filter is not None and row[0] != dataset_filter:
            continue
        result.append({
            "dataset_id": row[0],
            "table_name": row[1],
            "dataset_type": row[2],
            "source_name": row[3],
            "source_url": row[4],
            "source_license": row[5],
            "source_version": row[6],
            "captured_at": row[7].isoformat() if row[7] else None,
            "row_count": int(row[8]),
            "columns": json.loads(row[9]) if isinstance(row[9], str) else row[9],
            "notes": row[10],
            "file_name": row[11],
            "file_size_bytes": row[12],
            "sha256": row[13],
            "geometry_column": row[14],
            "geometry_type": row[15],
            "srs_id": row[16],
            "coverage_metadata": (json.loads(row[17]) if isinstance(row[17], str) and row[17] else row[17]),
        })
    return result


def _is_transient_db_error(exc: Exception) -> bool:
    name = type(exc).__name__
    msg = str(exc).lower()
    transient_names = {
        "OperationalError",
        "InterfaceError",
        "DatabaseError",
        "TimeoutError",
        "ConnectionError",
        "ConnectionResetError",
        "BrokenPipeError",
        "OSError",
    }
    if name in transient_names:
        return True
    if name == "RuntimeError" and "falha ao conectar" in msg:
        return True
    return any(tok in msg for tok in ("connection", "timeout", "closed", "reset", "broken pipe", "eof"))


def _upload_batch_with_retry(
    migration_id: str,
    dataset_id: str,
    batch_index: int,
    records: list[tuple[int, dict[str, Any], bytes | None, int | None]],
    *,
    method: str,
    dsn: str | None,
    conn_holder: dict[str, Any],
    file_sha256: str | None,
    expected_rows: int,
    max_retries: int = 5,
    backoff_seconds: float = 1.5,
) -> int:
    from app.postgis import upload_staging_batch

    attempt = 0
    while True:
        attempt += 1
        try:
            if conn_holder.get("conn") is None or getattr(conn_holder["conn"], "closed", False):
                conn_holder["conn"] = postgis_connect(dsn, statement_timeout_ms=0)
            return upload_staging_batch(
                migration_id,
                dataset_id,
                batch_index,
                records,
                method=method,
                dsn=dsn,
                conn=conn_holder["conn"],
                file_sha256=file_sha256,
                expected_rows=expected_rows,
            )
        except Exception as exc:
            try:
                if conn_holder.get("conn") is not None:
                    conn_holder["conn"].close()
            except Exception:
                pass
            conn_holder["conn"] = None
            if attempt > max_retries or not _is_transient_db_error(exc):
                raise
            time.sleep(min(backoff_seconds * (2 ** (attempt - 1)), 20.0))


def run_migration(
    *,
    project_root: Path,
    dsn: str | None = None,
    dataset: str | None = None,
    batch_size: int = 500,
    max_batch_bytes: int = DEFAULT_MAX_BATCH_BYTES,
    method: str = "copy",
    migration_id: str | None = None,
    state_path: Path | None = None,
    resume: bool = False,
    prepare: bool = True,
    force_prepare: bool = False,
    force_migrate: bool = False,
    verify: bool = True,
    json_progress: bool = False,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
    max_batch_retries: int = 5,
    on_batch_committed: Callable[[str, int, int], None] | None = None,
) -> dict[str, Any]:
    """Executa preparação, transferência em lotes com staging/retomada e validação."""
    load_local_env(project_root / ".env")
    eff_state_path = state_path or _default_state_path(project_root)
    store = MigrationProgressStore(eff_state_path)

    eff_migration_id = migration_id
    if not eff_migration_id:
        if resume and store.exists():
            loaded = store.load()
            eff_migration_id = loaded.get("migration_id")
        if not eff_migration_id:
            eff_migration_id = f"campinas-{CAMPINAS_DATA_VERSION}"

    store.start_or_resume(
        migration_id=eff_migration_id,
        data_version=CAMPINAS_DATA_VERSION,
        batch_size=batch_size,
        method=method,
        resume=resume,
    )

    if prepare:
        store.set_status("Preparando")
        prepare_campinas_sources(
            project_root,
            progress_store=store,
            json_progress=json_progress,
            progress_cb=progress_cb,
        )
        prepare_duckdb_campinas(
            project_root,
            force=force_prepare,
            progress_store=store,
            json_progress=json_progress,
            progress_cb=progress_cb,
        )

    datasets = _load_duckdb_datasets(dataset_filter=dataset)
    if dataset and not datasets:
        store.set_status("Falha", last_error=f"Dataset não encontrado no DuckDB: {dataset}")
        raise RuntimeError(f"Dataset não encontrado no DuckDB: {dataset}")
    if not datasets:
        store.set_status("Falha", last_error="Nenhum conjunto encontrado no DuckDB.")
        raise RuntimeError("Nenhum conjunto encontrado no DuckDB.")

    conn_diag = check_connection(dsn)
    _emit_event(
        {"event": "connection_checked", **{k: v for k, v in conn_diag.items() if k != "redacted"}},
        json_progress=json_progress,
        callback=progress_cb,
    )
    initialize_postgis(dsn)

    for meta in datasets:
        store.init_dataset(
            dataset_id=meta["dataset_id"],
            table_name=meta["table_name"],
            file_name=meta.get("file_name") or "",
            file_sha256=meta.get("sha256") or "",
            expected_rows=meta["row_count"],
            batch_size=batch_size,
        )

    total_expected_all = sum(m["row_count"] for m in datasets)
    store.set_status("Em transferência")

    conn_holder: dict[str, Any] = {"conn": None}
    migrated_summaries: list[dict[str, Any]] = []
    interrupted = False
    t_transfer_total = 0.0
    t_publish_total = 0.0
    t_analyze_total = 0.0

    try:
        with _InterruptGuard() as guard:
            for meta in datasets:
                ds_id = meta["dataset_id"]
                expected_rows = int(meta["row_count"])
                file_sha = meta.get("sha256") or ""

                remote_ds = get_remote_dataset_state(ds_id, dsn=dsn)
                if force_migrate:
                    remote_ds = {"exists_in_catalog": False, "feature_count": 0, "metadata": None}
                remote_staging = prepare_remote_staging(
                    eff_migration_id,
                    ds_id,
                    file_sha256=file_sha,
                    expected_rows=expected_rows,
                    dsn=dsn,
                )
                resume_offset = store.reconcile_dataset_with_remote(
                    ds_id,
                    expected_rows=expected_rows,
                    file_sha256=file_sha,
                    remote_dataset=remote_ds,
                    remote_staging=remote_staging,
                )

                if store.state["datasets"][ds_id]["published"] and not force_migrate:
                    _emit_event(
                        {
                            "event": "dataset_skipped",
                            "dataset_id": ds_id,
                            "committed_rows": expected_rows,
                            "expected_rows": expected_rows,
                            "reason": "já publicado com mesmo SHA-256 e contagem",
                        },
                        json_progress=json_progress,
                        callback=progress_cb,
                    )
                    migrated_summaries.append({
                        "dataset_id": ds_id,
                        "rows_migrated": expected_rows,
                        "skipped": True,
                    })
                    continue

                ds_t0 = time.perf_counter()
                committed = resume_offset
                start_batch_idx = int(remote_staging.get("last_batch", -1)) + 1
                total_batches = store.state["datasets"][ds_id]["total_batches"]

                if committed < expected_rows:
                    for batch_idx, batch_records in _dataset_staged_batches(
                        meta,
                        batch_size=batch_size,
                        start_offset=resume_offset,
                        start_batch_index=start_batch_idx,
                        max_batch_bytes=max_batch_bytes,
                    ):
                        inserted = _upload_batch_with_retry(
                            eff_migration_id,
                            ds_id,
                            batch_idx,
                            batch_records,
                            method=method,
                            dsn=dsn,
                            conn_holder=conn_holder,
                            file_sha256=file_sha,
                            expected_rows=expected_rows,
                            max_retries=max_batch_retries,
                        )
                        committed += inserted
                        elapsed = max(time.perf_counter() - ds_t0, 0.001)
                        session_rows = committed - resume_offset
                        rate_rpm = (session_rows / elapsed) * 60.0 if session_rows > 0 else 0.0
                        remaining = max(expected_rows - committed, 0)
                        eta_s = (remaining / (session_rows / elapsed)) if session_rows > 0 else None
                        store.update_dataset(
                            ds_id,
                            status="Em transferência",
                            processed_rows=committed,
                            committed_rows=committed,
                            last_committed_batch=batch_idx,
                            elapsed_seconds=elapsed,
                            rate_rows_per_min=rate_rpm,
                        )
                        overall_committed = sum(
                            int(d.get("committed_rows", 0))
                            for d in store.state["datasets"].values()
                        )
                        _emit_event(
                            {
                                "event": "batch_committed",
                                "dataset_id": ds_id,
                                "batch_index": batch_idx,
                                "total_batches": total_batches,
                                "committed_rows": committed,
                                "expected_rows": expected_rows,
                                "percent": round((committed / expected_rows) * 100, 1) if expected_rows else 100.0,
                                "rate_rows_per_min": round(rate_rpm, 1),
                                "elapsed_seconds": round(elapsed, 2),
                                "eta_seconds": round(eta_s, 1) if eta_s is not None else None,
                                "overall_committed": overall_committed,
                                "overall_expected": total_expected_all,
                                "overall_percent": round((overall_committed / total_expected_all) * 100, 1) if total_expected_all else 100.0,
                            },
                            json_progress=json_progress,
                            callback=progress_cb,
                        )
                        if on_batch_committed:
                            on_batch_committed(ds_id, batch_idx, committed)
                        if guard.stop_requested:
                            interrupted = True
                            store.update_dataset(ds_id, status="Interrompida")
                            break

                ds_transfer_elapsed = time.perf_counter() - ds_t0
                t_transfer_total += ds_transfer_elapsed

                if interrupted:
                    break

                # Fecha conexão de carga antes da publicação transacional
                if conn_holder.get("conn") is not None:
                    try:
                        conn_holder["conn"].close()
                    except Exception:
                        pass
                    conn_holder["conn"] = None

                pub = publish_staged_dataset(
                    eff_migration_id,
                    meta,
                    dsn=dsn,
                    analyze=True,
                )
                t_publish_total += pub["publish_seconds"]
                t_analyze_total += pub["analyze_seconds"]
                store.update_dataset(
                    ds_id,
                    status="Concluída",
                    processed_rows=expected_rows,
                    committed_rows=expected_rows,
                    published=True,
                    last_error="",
                )
                _emit_event(
                    {
                        "event": "dataset_published",
                        "dataset_id": ds_id,
                        "rows_published": pub["rows_published"],
                        "publish_seconds": pub["publish_seconds"],
                        "analyze_seconds": pub["analyze_seconds"],
                        "geometry": bool(meta.get("geometry_column")),
                        "srid": meta.get("srs_id"),
                    },
                    json_progress=json_progress,
                    callback=progress_cb,
                )
                migrated_summaries.append({
                    "dataset_id": ds_id,
                    "rows_migrated": pub["rows_published"],
                    "geometry": bool(meta.get("geometry_column")),
                    "srid": meta.get("srs_id"),
                    "publish_seconds": pub["publish_seconds"],
                    "analyze_seconds": pub["analyze_seconds"],
                })
    except MigrationInterrupted:
        interrupted = True
    except Exception as exc:
        store.add_timing("transfer_seconds", t_transfer_total)
        store.add_timing("publish_seconds", t_publish_total)
        store.add_timing("analyze_seconds", t_analyze_total)
        store.set_status("Falha", last_error=redact_dsn(str(exc)))
        raise
    finally:
        if conn_holder.get("conn") is not None:
            try:
                conn_holder["conn"].close()
            except Exception:
                pass

    store.add_timing("transfer_seconds", t_transfer_total)
    store.add_timing("publish_seconds", t_publish_total)
    store.add_timing("analyze_seconds", t_analyze_total)

    if interrupted:
        store.set_status("Interrompida")
        return {
            "status": "Interrompida",
            "migration_id": eff_migration_id,
            "summary": store.summary(),
            "datasets": migrated_summaries,
        }

    verification_report = None
    if verify:
        verification_report = verify_migration(
            dsn=dsn,
            dataset=dataset,
            progress_store=store,
        )
        if not verification_report["passed"]:
            store.set_status("Falha", last_error="Falha na validação pós-migração.")
            raise RuntimeError(
                f"Validação pós-migração falhou: {verification_report['failures']}"
            )

    store.set_status("Concluída")
    return {
        "status": "Concluída",
        "migration_id": eff_migration_id,
        "summary": store.summary(),
        "datasets": migrated_summaries,
        "verification": verification_report,
    }


def verify_migration(
    *,
    dsn: str | None = None,
    dataset: str | None = None,
    progress_store: MigrationProgressStore | None = None,
    include_manifest_check: bool = False,
) -> dict[str, Any]:
    """Executa conferência independente entre DuckDB, metadados e PostgreSQL/PostGIS."""
    t0 = time.perf_counter()
    datasets = _load_duckdb_datasets(dataset_filter=dataset)
    if not datasets:
        raise RuntimeError("Nenhum conjunto encontrado no DuckDB local para conferência.")

    expected_manifest = expected_campinas_datasets()
    results: list[dict[str, Any]] = []
    failures: list[str] = []

    for meta in datasets:
        ds_id = meta["dataset_id"]
        duck_count = _duckdb_table_row_count(meta["table_name"])
        report = verify_dataset_integrity(meta, dsn=dsn)
        report["duckdb_table_rows"] = duck_count
        if duck_count != meta["row_count"]:
            report["passed"] = False
            report["issues"].append(
                f"Contagem DuckDB divergente dos metadados: {duck_count} != {meta['row_count']}"
            )
        if include_manifest_check and ds_id in expected_manifest:
            if expected_manifest[ds_id] != meta["row_count"]:
                report["passed"] = False
                report["issues"].append(
                    f"Contagem diverge do manifesto Campinas: {meta['row_count']} != {expected_manifest[ds_id]}"
                )
        results.append(report)
        if not report["passed"]:
            failures.extend(f"{ds_id}: {issue}" for issue in report["issues"])

    if include_manifest_check and dataset is None:
        present_ids = {r["dataset_id"] for r in results}
        missing_manifest = sorted(set(expected_manifest) - present_ids)
        if missing_manifest:
            failures.append(f"Conjuntos do manifesto ausentes: {', '.join(missing_manifest)}")

    duration = round(time.perf_counter() - t0, 4)
    if progress_store:
        progress_store.add_timing("verify_seconds", duration)

    return {
        "passed": len(failures) == 0,
        "datasets_checked": len(results),
        "failures": failures,
        "duration_seconds": duration,
        "datasets": results,
    }


def _configure_db_path(db_path: str | None) -> None:
    if db_path:
        resolved = Path(db_path).resolve()
        os.environ["CAR_ACESSO_DB_PATH"] = str(resolved)
        app_db.DB_PATH = resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Prepara dados CAR em DuckDB e migra para PostgreSQL/PostGIS com retomada."
    )
    parser.add_argument("--project-root", default=None, help="Diretório prototype/car-acesso.")
    parser.add_argument("--db-path", default=None, help="Caminho do banco DuckDB local.")
    parser.add_argument("--state-file", default=None, help="Caminho do arquivo JSON de progresso.")
    parser.add_argument("--migration-id", default=None, help="Identificador da execução.")
    parser.add_argument("--dataset", default=None, help="Migra apenas o dataset_id informado.")
    parser.add_argument("--batch-size", type=int, default=500, help="Registros por lote (1..10000).")
    parser.add_argument("--max-batch-bytes", type=int, default=DEFAULT_MAX_BATCH_BYTES)
    parser.add_argument("--method", choices=("copy", "executemany"), default="copy")
    parser.add_argument("--check-connection", action="store_true", help="Valida conexão e PostGIS.")
    parser.add_argument("--prepare-only", action="store_true", help="Baixa, valida SHA-256 e prepara DuckDB.")
    parser.add_argument("--skip-prepare", action="store_true", help="Pula download e preparação DuckDB.")
    parser.add_argument("--force-prepare", action="store_true", help="Reimporta DuckDB mesmo sem mudanças.")
    parser.add_argument("--force-migrate", action="store_true", help="Reenvia mesmo conjuntos já publicados.")
    parser.add_argument("--resume", action="store_true", help="Retoma migração interrompida.")
    parser.add_argument("--status", action="store_true", help="Exibe estado atual salvo localmente.")
    parser.add_argument("--verify-only", action="store_true", help="Valida integridade no banco remoto.")
    parser.add_argument("--no-verify", action="store_true", help="Não executa conferência automática no final.")
    parser.add_argument("--legacy-replace", action="store_true", help="Usa replace_dataset direto.")
    parser.add_argument("--json-progress", action="store_true", help="Emite eventos de progresso em JSON.")
    parser.add_argument("--report-json", default=None, help="Salva relatório JSON no caminho informado.")
    args = parser.parse_args(argv)

    if not 1 <= args.batch_size <= 10000:
        parser.error("--batch-size deve estar entre 1 e 10000.")

    root = _project_root(args.project_root)
    load_local_env(root / ".env")
    _configure_db_path(args.db_path)
    state_path = Path(args.state_file) if args.state_file else _default_state_path(root)

    if args.status:
        store = MigrationProgressStore(state_path)
        if not store.exists():
            print(json.dumps({"status": "Sem execução registrada", "state_file": str(state_path)}, ensure_ascii=False, indent=2))
            return 0
        data = store.load()
        print(json.dumps({"summary": store.summary(), "state": data}, ensure_ascii=False, indent=2))
        return 0

    if args.check_connection:
        info = dsn_connection_info()
        diag = check_connection()
        print(json.dumps({"connection_info": {k: v for k, v in info.items() if k != "redacted"}, "diagnostics": diag}, ensure_ascii=False, indent=2))
        return 0

    if args.prepare_only:
        store = MigrationProgressStore(state_path)
        store.start_or_resume(
            migration_id=args.migration_id or f"campinas-{CAMPINAS_DATA_VERSION}",
            data_version=CAMPINAS_DATA_VERSION,
            batch_size=args.batch_size,
            method=args.method,
            resume=False,
        )
        store.set_status("Preparando")
        dl = prepare_campinas_sources(root, progress_store=store, json_progress=args.json_progress)
        prep = prepare_duckdb_campinas(root, force=args.force_prepare, progress_store=store, json_progress=args.json_progress)
        store.set_status("Pendente")
        payload = {"download": dl, "duckdb": prep}
        if args.report_json:
            Path(args.report_json).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if args.verify_only:
        store = MigrationProgressStore(state_path) if state_path.is_file() else None
        if store:
            store.load()
        report = verify_migration(
            dataset=args.dataset,
            progress_store=store,
            include_manifest_check=(args.dataset is None),
        )
        if args.report_json:
            Path(args.report_json).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["passed"] else 1

    if args.legacy_replace:
        initialize_duckdb()
        initialize_postgis()
        selected = _load_duckdb_datasets(dataset_filter=args.dataset)
        if args.dataset and not selected:
            parser.error(f"Dataset não encontrado no DuckDB: {args.dataset}")
        for metadata in selected:
            count = replace_dataset(metadata, _dataset_rows(metadata, args.batch_size), method=args.method)
            if count != metadata["row_count"]:
                raise RuntimeError(f"{metadata['dataset_id']}: destino recebeu {count}, origem declara {metadata['row_count']} registros.")
            print(json.dumps({"dataset_id": metadata["dataset_id"], "rows_migrated": count,
                              "geometry": bool(metadata["geometry_column"]), "srid": metadata["srs_id"]},
                             ensure_ascii=False))
        print(f"Migração concluída: {len(selected)} conjunto(s).")
        return 0

    result = run_migration(
        project_root=root,
        dataset=args.dataset,
        batch_size=args.batch_size,
        max_batch_bytes=args.max_batch_bytes,
        method=args.method,
        migration_id=args.migration_id,
        state_path=state_path,
        resume=args.resume,
        prepare=not args.skip_prepare,
        force_prepare=args.force_prepare,
        force_migrate=args.force_migrate,
        verify=not args.no_verify,
        json_progress=args.json_progress,
    )
    if args.report_json:
        Path(args.report_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report_json).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return EXIT_INTERRUPTED if result["status"] == "Interrompida" else 0


if __name__ == "__main__":
    sys.exit(main())
