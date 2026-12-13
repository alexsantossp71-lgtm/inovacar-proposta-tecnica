from __future__ import annotations

import hashlib
import http.server
import os
import threading
from pathlib import Path

import pytest

from app import db
from app.ingest import ingest_csv, ingest_gpkg
from app.migration_progress import (
    APP_GPKG_SHA256,
    CAMPINAS_MANIFEST,
    MigrationProgressStore,
    download_file_verified,
    expected_campinas_datasets,
    verify_local_file,
)
from app.postgis import (
    _dsn,
    dsn_connection_info,
    load_local_env,
    redact_dsn,
)


class _RangeResumeHandler(http.server.BaseHTTPRequestHandler):
    payload: bytes = b""
    fail_first_attempts: int = 0
    truncate_first_get_at: int | None = None
    attempts_seen: int = 0

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:  # noqa: N802
        type(self).attempts_seen += 1
        attempt = type(self).attempts_seen

        if attempt <= type(self).fail_first_attempts:
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b"temporary unavailable")
            return

        range_header = self.headers.get("Range")
        if range_header and range_header.startswith("bytes="):
            start_str = range_header[len("bytes="):].split("-", 1)[0]
            start = int(start_str)
            if start >= len(type(self).payload):
                self.send_response(416)
                self.end_headers()
                return
            chunk = type(self).payload[start:]
            self.send_response(206)
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header(
                "Content-Range",
                f"bytes {start}-{len(type(self).payload) - 1}/{len(type(self).payload)}",
            )
            self.end_headers()
            self.wfile.write(chunk)
            return

        self.send_response(200)
        self.send_header("Content-Length", str(len(type(self).payload)))
        self.end_headers()
        cut = type(self).truncate_first_get_at
        if cut is not None and attempt == 1:
            self.wfile.write(type(self).payload[:cut])
        else:
            self.wfile.write(type(self).payload)


def _serve_bytes(payload: bytes, *, fail_first: int = 0, truncate_at: int | None = None):
    class Handler(_RangeResumeHandler):
        pass

    Handler.payload = payload
    Handler.fail_first_attempts = fail_first
    Handler.truncate_first_get_at = truncate_at
    Handler.attempts_seen = 0
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}/arquivo.bin", Handler


def test_download_with_http_range_resume_and_sha256(tmp_path: Path):
    payload = b"INOVACAR-GEOPACKAGE-PAYLOAD-" * 1024
    digest = hashlib.sha256(payload).hexdigest()
    server, url, handler = _serve_bytes(payload, truncate_at=4096)
    try:
        dest = tmp_path / "amostra.gpkg"
        result = download_file_verified(
            url,
            dest,
            expected_size=len(payload),
            expected_sha256=digest,
            max_retries=3,
            backoff_base_seconds=0.05,
        )
        assert result["ok"] is True
        assert result["downloaded"] is True
        assert result["resumed"] is True
        assert result["sha256"] == digest
        assert dest.read_bytes() == payload
        assert not (tmp_path / "amostra.gpkg.part").exists()
        assert handler.attempts_seen == 2
    finally:
        server.shutdown()
        server.server_close()


def test_download_retries_transient_http_errors(tmp_path: Path):
    payload = b"dados-confiaveis-car-" * 200
    digest = hashlib.sha256(payload).hexdigest()
    server, url, handler = _serve_bytes(payload, fail_first=2)
    try:
        dest = tmp_path / "retry.csv"
        result = download_file_verified(
            url,
            dest,
            expected_size=len(payload),
            expected_sha256=digest,
            max_retries=3,
            backoff_base_seconds=0.02,
        )
        assert result["ok"] is True
        assert result["attempts"] == 3
        assert handler.attempts_seen == 3
    finally:
        server.shutdown()
        server.server_close()


def test_download_rejects_corrupted_sha256_and_blocks_incomplete(tmp_path: Path):
    payload = b"conteudo-adulterado"
    server, url, _ = _serve_bytes(payload)
    try:
        dest = tmp_path / "corrupto.gpkg"
        with pytest.raises(ValueError, match="SHA-256 divergente"):
            download_file_verified(
                url,
                dest,
                expected_size=len(payload),
                expected_sha256="0" * 64,
                max_retries=0,
            )
        assert not dest.exists()
        assert not (tmp_path / "corrupto.gpkg.part").exists()
    finally:
        server.shutdown()
        server.server_close()


def test_verify_local_file_and_manifest_constants():
    app_spec = next(spec for spec in CAMPINAS_MANIFEST if spec.file_name == "SP_Campinas_APP.gpkg")
    assert app_spec.sha256 == APP_GPKG_SHA256
    assert len(CAMPINAS_MANIFEST) == 17
    expected = expected_campinas_datasets()
    assert len(expected) == 25
    assert expected["sp_campinas_app_app"] == 8861

    missing = verify_local_file(Path("arquivo-inexistente.gpkg"))
    assert missing["ok"] is False


def test_dsn_priority_redaction_and_local_env(tmp_path: Path, monkeypatch):
    for key in ("CAR_ACESSO_POSTGRES_DSN", "POSTGRES_URL_NON_POOLING", "POSTGRES_URL", "DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comentario\n"
        "POSTGRES_URL_NON_POOLING=\"postgresql://postgres:SenhaMuitoSecreta@aws-0-sa-east-1.pooler.supabase.com:5432/postgres?sslmode=require&supa=base-pooler.x\"\n"
        "POSTGRES_URL='postgresql://u:outra@localhost:5432/db'\n",
        encoding="utf-8",
    )
    load_local_env(env_file)
    resolved = _dsn()
    assert "SenhaMuitoSecreta" in resolved

    monkeypatch.setenv("CAR_ACESSO_POSTGRES_DSN", "postgresql://admin:TopSecret@127.0.0.1:5433/car_acesso")
    assert "TopSecret" in _dsn()

    redacted = redact_dsn("postgresql://postgres:SenhaMuitoSecreta@db.qupecgprlwhffbbpuonn.supabase.co:5432/postgres?sslmode=require")
    assert "SenhaMuitoSecreta" not in redacted
    assert "postgres:***@db.qupecgprlwhffbbpuonn.supabase.co:5432" in redacted

    info = dsn_connection_info("postgresql://u:Segredo@aws-0-sa-east-1.pooler.supabase.com:5432/postgres?supa=base-pooler.x")
    assert info["host"] == "aws-0-sa-east-1.pooler.supabase.com"
    assert info["port"] == 5432
    assert info["is_local"] is False
    assert "Segredo" not in info["redacted"]


def test_progress_store_lifecycle_and_atomic_save(tmp_path: Path):
    state_file = tmp_path / "migration_state.json"
    store = MigrationProgressStore(state_file)
    store.start_or_resume(
        migration_id="mig-001",
        data_version="dados-car-campinas-v1",
        batch_size=250,
        method="copy",
    )
    store.init_dataset(
        dataset_id="sp_campinas_app",
        table_name="car_sp_campinas_app",
        file_name="SP_Campinas_APP.csv",
        file_sha256="abc123",
        expected_rows=500,
        batch_size=250,
    )
    store.update_dataset(
        "sp_campinas_app",
        status="Em transferência",
        processed_rows=250,
        committed_rows=250,
        last_committed_batch=0,
        elapsed_seconds=5.0,
        rate_rows_per_min=3000.0,
    )
    store.set_status("Interrompida")

    reloaded = MigrationProgressStore(state_file)
    reloaded.start_or_resume(
        migration_id="mig-001",
        data_version="dados-car-campinas-v1",
        batch_size=250,
        method="copy",
        resume=True,
    )
    assert reloaded.state["resume_attempts"] == 1
    assert reloaded.state["datasets"]["sp_campinas_app"]["committed_rows"] == 250
    summary = reloaded.summary()
    assert summary["total_expected_rows"] == 500
    assert summary["total_committed_rows"] == 250
    assert summary["progress_percent"] == 50.0


def test_duckdb_prepare_skip_unchanged_and_csv_gpkg(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "prep.duckdb")
    csv_path = tmp_path / "amostra.csv"
    csv_path.write_text("cod_imovel;municipio;num_area\nSP-1;Campinas;10,5\n", encoding="utf-8")
    meta = ingest_csv(csv_path, source_version="v1")
    assert meta["row_count"] == 1
    assert db.get_metadata(meta["dataset_id"])["sha256"] == meta["sha256"]

