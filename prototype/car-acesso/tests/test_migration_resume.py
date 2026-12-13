from __future__ import annotations

import os
import sqlite3
import struct
from pathlib import Path

import pytest
from shapely import to_wkb
from shapely.geometry import Polygon

from app import db
from app.ingest import ingest_csv, ingest_gpkg
from app.migrate_postgis import run_migration
from app.migration_progress import MigrationProgressStore
from app.postgis import connect, initialize, query_features, replace_dataset


def _require_dsn() -> str:
    dsn = os.getenv("CAR_ACESSO_POSTGRES_DSN")
    if not dsn:
        pytest.skip("PostgreSQL/PostGIS de integração não configurado (CAR_ACESSO_POSTGRES_DSN).")
    return dsn


def _make_sample_gpkg(path: Path, table_name: str, count: int) -> None:
    with sqlite3.connect(path) as con:
        con.execute("CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT, identifier TEXT, description TEXT DEFAULT '', last_change TEXT DEFAULT '', min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE, srs_id INTEGER)")
        con.execute("CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT, geometry_type_name TEXT, srs_id INTEGER, z TINYINT, m TINYINT)")
        con.execute(f"CREATE TABLE {table_name} (fid INTEGER PRIMARY KEY, cod_imovel TEXT, municipio TEXT, the_geom BLOB, num_area REAL)")
        con.execute(f"INSERT INTO gpkg_contents(table_name,data_type,identifier,srs_id) VALUES ('{table_name}','features','{table_name}',4326)")
        con.execute(f"INSERT INTO gpkg_geometry_columns VALUES ('{table_name}','the_geom','MULTIPOLYGON',4326,0,0)")
        for idx in range(count):
            x0 = -47.10 + (idx * 0.001)
            poly = Polygon([(x0, -22.90), (x0 + 0.0005, -22.90), (x0 + 0.0005, -22.8995), (x0, -22.8995), (x0, -22.90)])
            gpkg_blob = bytes([71, 80, 0, 3]) + struct.pack("<i4d", 4326, x0, x0 + 0.0005, -22.90, -22.8995) + to_wkb(poly)
            con.execute(
                f"INSERT INTO {table_name} VALUES (?, ?, ?, ?, ?)",
                (idx + 1, f"SP-CAMP-{idx:04d}", "Campinas", gpkg_blob, 5.25 + idx),
            )


def test_interruption_resume_no_duplication_and_safe_swap(tmp_path: Path, monkeypatch):
    dsn = _require_dsn()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "resume.duckdb")

    gpkg = tmp_path / "itest_resume.gpkg"
    _make_sample_gpkg(gpkg, "APP", 25)
    metas = ingest_gpkg(gpkg, source_version="v1-old")
    dataset_id = metas[0]["dataset_id"]
    state_file = tmp_path / "state.json"

    initialize(dsn)
    try:
        # Publica versão anterior para garantir que não será apagada durante falha/interrupção
        old_meta = {**metas[0], "sha256": "versao-anterior-v0", "row_count": 1}
        replace_dataset(
            old_meta,
            [[({"cod_imovel": "OLD-0001", "municipio": "Campinas"}, to_wkb(Polygon([(-47.1, -22.9), (-47.0, -22.9), (-47.0, -22.8), (-47.1, -22.9)])), 4326)]],
            dsn,
        )

        # Primeira execução é interrompida de forma controlada após o 2º lote (batch_size=5 -> 10 registros em staging)
        import signal as signal_mod

        def interrupt_after_two(ds_id: str, batch_idx: int, committed: int) -> None:
            if batch_idx >= 1:
                signal_mod.raise_signal(signal_mod.SIGINT)

        interrupted_res = run_migration(
            project_root=tmp_path,
            dsn=dsn,
            dataset=dataset_id,
            batch_size=5,
            method="copy",
            migration_id="mig-resume-test",
            state_path=state_file,
            prepare=False,
            verify=False,
            on_batch_committed=interrupt_after_two,
        )
        assert interrupted_res["status"] == "Interrompida"
        assert interrupted_res["summary"]["total_committed_rows"] == 10

        # Versão anterior publicada continua intacta e consultável!
        live_during_interrupt = query_features(dataset_id, dsn=dsn)
        assert live_during_interrupt["total"] == 1
        assert live_during_interrupt["records"][0]["properties"]["cod_imovel"] == "OLD-0001"

        # Adultera o arquivo de estado local para simular estado local desatualizado (dizendo 0 lotes),
        # validando que a retomada consulta o banco remoto (staging tem 10 registros) e não duplica!
        store = MigrationProgressStore(state_file)
        store.load()
        store.state["datasets"][dataset_id]["committed_rows"] = 0
        store.state["datasets"][dataset_id]["last_committed_batch"] = -1
        store.save()

        # Retoma com batch_size diferente (7) para provar resiliência a troca de tamanho de lote
        resumed = run_migration(
            project_root=tmp_path,
            dsn=dsn,
            dataset=dataset_id,
            batch_size=7,
            method="copy",
            migration_id="mig-resume-test",
            state_path=state_file,
            resume=True,
            prepare=False,
            verify=True,
        )
        assert resumed["status"] == "Concluída"
        assert resumed["verification"]["passed"] is True

        # Verifica contagem exata (25, zero duplicações) e que a versão nova substituiu a antiga
        final_rows = query_features(dataset_id, limit=100, dsn=dsn)
        assert final_rows["total"] == 25
        codes = [r["properties"]["cod_imovel"] for r in final_rows["records"]]
        assert len(set(codes)) == 25
        assert "OLD-0001" not in codes
        assert "SP-CAMP-0000" in codes
        assert "SP-CAMP-0024" in codes
    finally:
        with connect(dsn) as conn:
            conn.execute("DELETE FROM car_datasets WHERE dataset_id = %s", (dataset_id,))
            conn.execute("DELETE FROM car_features_staging WHERE migration_id = %s", ("mig-resume-test",))
            conn.execute("DELETE FROM car_migration_checkpoints WHERE migration_id = %s", ("mig-resume-test",))


def test_transient_connection_loss_recovery_during_batch(tmp_path: Path, monkeypatch):
    dsn = _require_dsn()
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "conn_drop.duckdb")

    csv_file = tmp_path / "itest_drop.csv"
    rows = ["cod_imovel;municipio;num_area"] + [f"SP-DROP-{i:03d};Campinas;{i}.5" for i in range(15)]
    csv_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    meta = ingest_csv(csv_file, source_version="v1")
    dataset_id = meta["dataset_id"]
    state_file = tmp_path / "drop_state.json"

    import app.postgis as pg_mod

    original_upload = pg_mod.upload_staging_batch
    call_counter = {"n": 0}

    def flaky_upload(*args, **kwargs):
        call_counter["n"] += 1
        if call_counter["n"] == 2:
            raise ConnectionResetError("Conexão perdida simulada durante o lote 2")
        return original_upload(*args, **kwargs)

    monkeypatch.setattr(pg_mod, "upload_staging_batch", flaky_upload)

    initialize(dsn)
    try:
        result = run_migration(
            project_root=tmp_path,
            dsn=dsn,
            dataset=dataset_id,
            batch_size=5,
            method="executemany",
            migration_id="mig-drop-test",
            state_path=state_file,
            prepare=False,
            verify=True,
            max_batch_retries=3,
        )
        assert result["status"] == "Concluída"
        assert call_counter["n"] >= 4  # 3 lotes + 1 retry
        final = query_features(dataset_id, limit=50, dsn=dsn)
        assert final["total"] == 15
    finally:
        with connect(dsn) as conn:
            conn.execute("DELETE FROM car_datasets WHERE dataset_id = %s", (dataset_id,))
            conn.execute("DELETE FROM car_features_staging WHERE migration_id = %s", ("mig-drop-test",))
            conn.execute("DELETE FROM car_migration_checkpoints WHERE migration_id = %s", ("mig-drop-test",))
