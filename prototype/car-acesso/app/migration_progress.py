"""Controle persistente de progresso, manifesto de arquivos e download verificável."""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.ingest import sha256_file
from app.postgis import redact_dsn

CAMPINAS_DATA_VERSION = "dados-car-campinas-v1"
DEFAULT_CAR_SOURCE = "Consulta Pública CAR"
DEFAULT_CAR_URL = "https://consulta.car.gov.br/"
DEFAULT_CAR_LICENSE = "Pendente de confirmação"

VALID_STATUSES: tuple[str, ...] = (
    "Pendente",
    "Preparando",
    "Em transferência",
    "Interrompida",
    "Concluída",
    "Falha",
)

APP_GPKG_RELEASE_URL = (
    "https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/"
    "releases/download/dados-car-campinas-v1/SP_Campinas_APP.gpkg"
)
APP_GPKG_SHA256 = "3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9"
REPO_RAW_BASE_URL = (
    "https://raw.githubusercontent.com/alexsantossp71-lgtm/"
    "inovacar-proposta-tecnica/main/prototype/car-acesso"
)


@dataclass(frozen=True)
class SourceFileSpec:
    relative_path: str
    file_name: str
    kind: str  # "csv" | "gpkg"
    size_bytes: int
    sha256: str
    download_url: str
    expected_datasets: dict[str, int]


CAMPINAS_MANIFEST: tuple[SourceFileSpec, ...] = (
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_APP.gpkg",
        file_name="SP_Campinas_APP.gpkg",
        kind="gpkg",
        size_bytes=32395264,
        sha256=APP_GPKG_SHA256,
        download_url=APP_GPKG_RELEASE_URL,
        expected_datasets={
            "sp_campinas_app_app": 8861,
            "sp_campinas_app_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_AREA_CONSOLIDADA.gpkg",
        file_name="SP_Campinas_AREA_CONSOLIDADA.gpkg",
        kind="gpkg",
        size_bytes=8204288,
        sha256="7425cefd76ae3425fb2c98b0950425668a27872c8ce88419e92da03996c17fac",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/cpkg/SP_Campinas_AREA_CONSOLIDADA.gpkg",
        expected_datasets={
            "sp_campinas_area_consolidada_area_consolidada": 2275,
            "sp_campinas_area_consolidada_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_AREA_POUSIO.gpkg",
        file_name="SP_Campinas_AREA_POUSIO.gpkg",
        kind="gpkg",
        size_bytes=57344,
        sha256="56f8e6008a9b6779656857da729704dcc4c0c4a7f0a988030203ec95aa80863d",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/cpkg/SP_Campinas_AREA_POUSIO.gpkg",
        expected_datasets={
            "sp_campinas_area_pousio_area_pousio": 8,
            "sp_campinas_area_pousio_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_HIDROGRAFIA.gpkg",
        file_name="SP_Campinas_HIDROGRAFIA.gpkg",
        kind="gpkg",
        size_bytes=13377536,
        sha256="26cac6611e0a7d6f9c9405baa3c7b486ff3fb18fbae43694e0e97036c49fadb3",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/cpkg/SP_Campinas_HIDROGRAFIA.gpkg",
        expected_datasets={
            "sp_campinas_hidrografia_hidrografia": 2586,
            "sp_campinas_hidrografia_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_RESERVA_LEGAL.gpkg",
        file_name="SP_Campinas_RESERVA_LEGAL.gpkg",
        kind="gpkg",
        size_bytes=6361088,
        sha256="ea0fa21a8ace7665e692c5329b9b76a718cbbbfcdeba6032f67e650b697b82c9",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/cpkg/SP_Campinas_RESERVA_LEGAL.gpkg",
        expected_datasets={
            "sp_campinas_reserva_legal_reserva_legal": 2003,
            "sp_campinas_reserva_legal_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_SERVIDAO_ADMINISTRATIVA.gpkg",
        file_name="SP_Campinas_SERVIDAO_ADMINISTRATIVA.gpkg",
        kind="gpkg",
        size_bytes=786432,
        sha256="ee04d5eea4480daacb7daae0b04e215f9b459191250077e3c2bb7dc2ce8c5171",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/cpkg/SP_Campinas_SERVIDAO_ADMINISTRATIVA.gpkg",
        expected_datasets={
            "sp_campinas_servidao_administrativa_servidao_administrativa": 824,
            "sp_campinas_servidao_administrativa_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_USO_RESTRITO.gpkg",
        file_name="SP_Campinas_USO_RESTRITO.gpkg",
        kind="gpkg",
        size_bytes=147456,
        sha256="f69e4f126ae75b473a1031867330a0652adef7f6891e304711f724c80f4c0e3f",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/cpkg/SP_Campinas_USO_RESTRITO.gpkg",
        expected_datasets={
            "sp_campinas_uso_restrito_uso_restrito": 131,
            "sp_campinas_uso_restrito_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/cpkg/SP_Campinas_VEGETACAO_NATIVA.gpkg",
        file_name="SP_Campinas_VEGETACAO_NATIVA.gpkg",
        kind="gpkg",
        size_bytes=6578176,
        sha256="a0138d14fe192a4abb73738fbbe0c634c6075eeaeeeecb0be1c415953f0e44ac",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/cpkg/SP_Campinas_VEGETACAO_NATIVA.gpkg",
        expected_datasets={
            "sp_campinas_vegetacao_nativa_vegetacao_nativa": 2035,
            "sp_campinas_vegetacao_nativa_dicionario": 8,
        },
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_APP.csv",
        file_name="SP_Campinas_APP.csv",
        kind="csv",
        size_bytes=1537760,
        sha256="b2a029fbfa52a5b28f51a71e1d3a2317f3b6138aed15f8301c0e774c1377d3da",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_APP.csv",
        expected_datasets={"sp_campinas_app": 8861},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_AREA_CONSOLIDADA.csv",
        file_name="SP_Campinas_AREA_CONSOLIDADA.csv",
        kind="csv",
        size_bytes=308761,
        sha256="d91f1394974de719aede2111c309554fb5165ef8de6e67bf4fe8242b274e077b",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_AREA_CONSOLIDADA.csv",
        expected_datasets={"sp_campinas_area_consolidada": 2275},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_AREA_IMOVEL.csv",
        file_name="SP_Campinas_AREA_IMOVEL.csv",
        kind="csv",
        size_bytes=425329,
        sha256="4edfa8bdcd0d61eb7c382bb0d80f16f6fb3893ee98261966cd2c59233df0e3da",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_AREA_IMOVEL.csv",
        expected_datasets={"sp_campinas_area_imovel": 2500},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_AREA_POUSIO.csv",
        file_name="SP_Campinas_AREA_POUSIO.csv",
        kind="csv",
        size_bytes=1169,
        sha256="67a925ce74eef69575d6953958558aa818572fb2217fcf02652100d65a3d43df",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_AREA_POUSIO.csv",
        expected_datasets={"sp_campinas_area_pousio": 8},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_HIDROGRAFIA.csv",
        file_name="SP_Campinas_HIDROGRAFIA.csv",
        kind="csv",
        size_bytes=423511,
        sha256="f52e11c4172f7f1aa228eac34d72c004c9c646522e0fc537348aa6b4baa9c53e",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_HIDROGRAFIA.csv",
        expected_datasets={"sp_campinas_hidrografia": 2586},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_RESERVA_LEGAL.csv",
        file_name="SP_Campinas_RESERVA_LEGAL.csv",
        kind="csv",
        size_bytes=280425,
        sha256="9d5071d8e8cc186470f58b742901e265f1507c911f8115082494b5612bbf9265",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_RESERVA_LEGAL.csv",
        expected_datasets={"sp_campinas_reserva_legal": 2003},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_SERVIDAO_ADMINISTRATIVA.csv",
        file_name="SP_Campinas_SERVIDAO_ADMINISTRATIVA.csv",
        kind="csv",
        size_bytes=122442,
        sha256="2fb0656632fc441e6a4aa15780d5ac354b80e579c945b7350db861e6c2a40324",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_SERVIDAO_ADMINISTRATIVA.csv",
        expected_datasets={"sp_campinas_servidao_administrativa": 824},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_USO_RESTRITO.csv",
        file_name="SP_Campinas_USO_RESTRITO.csv",
        kind="csv",
        size_bytes=19171,
        sha256="fd6449e4bff41ee1f48799240d98a21ffc5ac50892daebb0f4a5517a369b2f92",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_USO_RESTRITO.csv",
        expected_datasets={"sp_campinas_uso_restrito": 131},
    ),
    SourceFileSpec(
        relative_path="data/originais/csv/SP_Campinas_VEGETACAO_NATIVA.csv",
        file_name="SP_Campinas_VEGETACAO_NATIVA.csv",
        kind="csv",
        size_bytes=309630,
        sha256="a79c7147583db807a9dfb1cc8a971007a223958d734e4d01657efc8ad5e75864",
        download_url=f"{REPO_RAW_BASE_URL}/data/originais/csv/SP_Campinas_VEGETACAO_NATIVA.csv",
        expected_datasets={"sp_campinas_vegetacao_nativa": 2035},
    ),
)


def expected_campinas_datasets() -> dict[str, int]:
    """Retorna o mapa dataset_id -> quantidade esperada para todos os 25 conjuntos."""
    expected: dict[str, int] = {}
    for spec in CAMPINAS_MANIFEST:
        expected.update(spec.expected_datasets)
    return expected


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def verify_local_file(
    path: Path,
    *,
    expected_size: int | None = None,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    """Valida existência, tamanho e SHA-256 de um arquivo local."""
    if not path.is_file():
        return {"ok": False, "reason": "Arquivo ausente", "path": str(path)}
    actual_size = path.stat().st_size
    if actual_size == 0:
        return {"ok": False, "reason": "Arquivo vazio", "path": str(path), "size_bytes": 0}
    if expected_size is not None and actual_size != expected_size:
        return {
            "ok": False,
            "reason": f"Tamanho divergente: obtido {actual_size}, esperado {expected_size}",
            "path": str(path),
            "size_bytes": actual_size,
        }
    actual_sha = sha256_file(path).lower()
    if expected_sha256 and actual_sha != expected_sha256.lower():
        return {
            "ok": False,
            "reason": f"SHA-256 divergente: obtido {actual_sha}, esperado {expected_sha256.lower()}",
            "path": str(path),
            "size_bytes": actual_size,
            "sha256": actual_sha,
        }
    return {
        "ok": True,
        "path": str(path),
        "size_bytes": actual_size,
        "sha256": actual_sha,
    }


def _parse_total_from_content_range(header: str | None) -> int | None:
    if not header or "/" not in header:
        return None
    total_part = header.rsplit("/", 1)[-1].strip()
    if total_part.isdigit():
        return int(total_part)
    return None


def download_file_verified(
    url: str,
    dest_path: str | Path,
    *,
    expected_size: int | None = None,
    expected_sha256: str | None = None,
    max_retries: int = 4,
    timeout_seconds: int = 60,
    chunk_size: int = 262144,
    backoff_base_seconds: float = 1.5,
    progress_cb: Callable[[int, int | None], None] | None = None,
) -> dict[str, Any]:
    """Baixa arquivo com retomada HTTP Range, retries transitórios e validação SHA-256."""
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    part_path = target.with_name(target.name + ".part")

    if target.is_file():
        check = verify_local_file(
            target, expected_size=expected_size, expected_sha256=expected_sha256
        )
        if check["ok"]:
            return {
                **check,
                "url": url,
                "downloaded": False,
                "resumed": False,
                "attempts": 0,
                "verified_at": utc_now_iso(),
            }
        target.unlink(missing_ok=True)

    attempts = 0
    resumed_any = False
    last_error: Exception | None = None

    while attempts <= max_retries:
        attempts += 1
        existing_bytes = part_path.stat().st_size if part_path.is_file() else 0
        if expected_size is not None and existing_bytes > expected_size:
            part_path.unlink(missing_ok=True)
            existing_bytes = 0

        headers = {"User-Agent": "InovaCAR-Migrador/1.0"}
        if existing_bytes > 0:
            headers["Range"] = f"bytes={existing_bytes}-"
        req = urllib.request.Request(url, headers=headers)

        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                status = getattr(resp, "status", resp.getcode())
                if status == 206:
                    resumed_any = existing_bytes > 0
                    mode = "ab"
                    total_bytes = _parse_total_from_content_range(
                        resp.headers.get("Content-Range")
                    ) or expected_size
                    written = existing_bytes
                else:
                    mode = "wb"
                    existing_bytes = 0
                    content_length = resp.headers.get("Content-Length")
                    total_bytes = (
                        int(content_length)
                        if content_length and content_length.isdigit()
                        else expected_size
                    )
                    written = 0

                with part_path.open(mode) as stream:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        stream.write(chunk)
                        written += len(chunk)
                        if progress_cb:
                            progress_cb(written, total_bytes)

            if total_bytes is not None and written != total_bytes:
                raise IOError(
                    f"Transferência incompleta de {target.name}: {written}/{total_bytes} bytes."
                )

            check = verify_local_file(
                part_path, expected_size=expected_size, expected_sha256=expected_sha256
            )
            if not check["ok"]:
                part_path.unlink(missing_ok=True)
                raise ValueError(check["reason"])

            os.replace(part_path, target)
            return {
                "ok": True,
                "path": str(target),
                "url": url,
                "size_bytes": check["size_bytes"],
                "sha256": check["sha256"],
                "downloaded": True,
                "resumed": resumed_any,
                "attempts": attempts,
                "verified_at": utc_now_iso(),
            }
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code == 416:
                if expected_size is not None and part_path.is_file() and part_path.stat().st_size == expected_size:
                    check = verify_local_file(
                        part_path, expected_size=expected_size, expected_sha256=expected_sha256
                    )
                    if check["ok"]:
                        os.replace(part_path, target)
                        return {
                            **check,
                            "url": url,
                            "downloaded": True,
                            "resumed": True,
                            "attempts": attempts,
                            "verified_at": utc_now_iso(),
                        }
                part_path.unlink(missing_ok=True)
            elif exc.code not in {408, 429, 500, 502, 503, 504}:
                raise RuntimeError(f"Erro HTTP {exc.code} ao baixar {url}") from exc
        except (
            urllib.error.URLError,
            http.client.IncompleteRead,
            TimeoutError,
            ConnectionError,
            OSError,
        ) as exc:
            last_error = exc

        if attempts <= max_retries:
            time.sleep(min(backoff_base_seconds * (2 ** (attempts - 1)), 15.0))

    raise RuntimeError(
        f"Falha ao baixar {target.name} após {attempts} tentativa(s): {last_error}"
    ) from last_error


class MigrationProgressStore:
    """Persistência local atômica do progresso de migração e retomada."""

    def __init__(self, state_path: str | Path) -> None:
        self.path = Path(state_path)
        self.state: dict[str, Any] = {}

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self) -> dict[str, Any]:
        if not self.path.is_file():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.state = data
        return data

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.state["updated_at"] = utc_now_iso()
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(
            json.dumps(self.state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, self.path)

    def start_or_resume(
        self,
        *,
        migration_id: str,
        data_version: str,
        batch_size: int,
        method: str,
        resume: bool = False,
    ) -> dict[str, Any]:
        if resume and self.path.is_file():
            existing = self.load()
            if existing.get("migration_id") == migration_id:
                existing["status"] = "Em transferência"
                existing["batch_size"] = batch_size
                existing["method"] = method
                existing["resume_attempts"] = int(existing.get("resume_attempts", 0)) + 1
                existing["finished_at"] = None
                self.state = existing
                self.save()
                return self.state

        if self.path.is_file():
            existing = self.load()
            if (
                existing.get("migration_id") == migration_id
                and existing.get("status") in {"Interrompida", "Falha", "Em transferência"}
            ):
                existing["status"] = "Em transferência"
                existing["batch_size"] = batch_size
                existing["method"] = method
                existing["resume_attempts"] = int(existing.get("resume_attempts", 0)) + 1
                existing["finished_at"] = None
                self.state = existing
                self.save()
                return self.state

        self.state = {
            "migration_id": migration_id,
            "data_version": data_version,
            "status": "Pendente",
            "batch_size": batch_size,
            "method": method,
            "started_at": utc_now_iso(),
            "updated_at": utc_now_iso(),
            "finished_at": None,
            "resume_attempts": 0,
            "files": {},
            "datasets": {},
            "timings": {
                "download_seconds": 0.0,
                "prepare_seconds": 0.0,
                "transfer_seconds": 0.0,
                "publish_seconds": 0.0,
                "analyze_seconds": 0.0,
                "verify_seconds": 0.0,
            },
            "last_error": None,
        }
        self.save()
        return self.state

    def set_status(self, status: str, *, last_error: str | None = None) -> None:
        if status not in VALID_STATUSES:
            raise ValueError(f"Estado de migração inválido: {status}")
        self.state["status"] = status
        if last_error is not None:
            self.state["last_error"] = redact_dsn(last_error)
        elif status == "Concluída":
            self.state["last_error"] = None
        if status in {"Concluída", "Falha", "Interrompida"}:
            self.state["finished_at"] = utc_now_iso()
        self.save()

    def record_file(self, file_name: str, info: dict[str, Any]) -> None:
        self.state.setdefault("files", {})[file_name] = info
        self.save()

    def init_dataset(
        self,
        *,
        dataset_id: str,
        table_name: str,
        file_name: str,
        file_sha256: str,
        expected_rows: int,
        batch_size: int,
    ) -> dict[str, Any]:
        datasets = self.state.setdefault("datasets", {})
        current = datasets.get(dataset_id)
        total_batches = (expected_rows + batch_size - 1) // batch_size if expected_rows else 0
        if current and current.get("file_sha256") == file_sha256:
            current["expected_rows"] = expected_rows
            current["total_batches"] = total_batches
            current["table_name"] = table_name
            current["file_name"] = file_name
            if current.get("status") not in {"Concluída"}:
                current["status"] = "Pendente"
        else:
            current = {
                "dataset_id": dataset_id,
                "table_name": table_name,
                "file_name": file_name,
                "file_sha256": file_sha256,
                "expected_rows": int(expected_rows),
                "processed_rows": 0,
                "committed_rows": 0,
                "last_committed_batch": -1,
                "total_batches": total_batches,
                "status": "Pendente",
                "published": False,
                "elapsed_seconds": 0.0,
                "rate_rows_per_min": 0.0,
                "last_error": None,
                "updated_at": utc_now_iso(),
            }
            datasets[dataset_id] = current
        self.save()
        return current

    def reconcile_dataset_with_remote(
        self,
        dataset_id: str,
        *,
        expected_rows: int,
        file_sha256: str,
        remote_dataset: dict[str, Any],
        remote_staging: dict[str, Any],
    ) -> int:
        """Usa o estado real do PostgreSQL remoto para determinar de onde retomar."""
        entry = self.state["datasets"][dataset_id]
        remote_meta = remote_dataset.get("metadata") or {}
        if (
            remote_dataset.get("exists_in_catalog")
            and int(remote_dataset.get("feature_count", 0)) == int(expected_rows)
            and remote_meta.get("sha256") == file_sha256
        ):
            entry["committed_rows"] = int(expected_rows)
            entry["processed_rows"] = int(expected_rows)
            entry["published"] = True
            entry["status"] = "Concluída"
            entry["last_error"] = None
            entry["updated_at"] = utc_now_iso()
            self.save()
            return int(expected_rows)

        contiguous = int(remote_staging.get("contiguous_rows", 0))
        last_batch = int(remote_staging.get("last_batch", -1))
        entry["committed_rows"] = contiguous
        entry["processed_rows"] = contiguous
        entry["last_committed_batch"] = last_batch
        entry["published"] = False
        if contiguous > 0:
            entry["status"] = "Em transferência"
        entry["updated_at"] = utc_now_iso()
        self.save()
        return contiguous

    def update_dataset(
        self,
        dataset_id: str,
        *,
        status: str | None = None,
        processed_rows: int | None = None,
        committed_rows: int | None = None,
        last_committed_batch: int | None = None,
        published: bool | None = None,
        elapsed_seconds: float | None = None,
        rate_rows_per_min: float | None = None,
        last_error: str | None = None,
        save: bool = True,
    ) -> dict[str, Any]:
        entry = self.state["datasets"][dataset_id]
        if status is not None:
            if status not in VALID_STATUSES:
                raise ValueError(f"Estado inválido: {status}")
            entry["status"] = status
        if processed_rows is not None:
            entry["processed_rows"] = int(processed_rows)
        if committed_rows is not None:
            entry["committed_rows"] = int(committed_rows)
        if last_committed_batch is not None:
            entry["last_committed_batch"] = int(last_committed_batch)
        if published is not None:
            entry["published"] = bool(published)
        if elapsed_seconds is not None:
            entry["elapsed_seconds"] = round(float(elapsed_seconds), 3)
        if rate_rows_per_min is not None:
            entry["rate_rows_per_min"] = round(float(rate_rows_per_min), 1)
        if last_error is not None:
            entry["last_error"] = redact_dsn(last_error)
        entry["updated_at"] = utc_now_iso()
        if save:
            self.save()
        return entry

    def add_timing(self, key: str, seconds: float) -> None:
        timings = self.state.setdefault("timings", {})
        timings[key] = round(float(timings.get(key, 0.0)) + float(seconds), 4)
        self.save()

    def summary(self) -> dict[str, Any]:
        datasets = self.state.get("datasets", {})
        total_expected = sum(int(d.get("expected_rows", 0)) for d in datasets.values())
        total_committed = sum(int(d.get("committed_rows", 0)) for d in datasets.values())
        completed = sum(1 for d in datasets.values() if d.get("status") == "Concluída")
        return {
            "migration_id": self.state.get("migration_id"),
            "data_version": self.state.get("data_version"),
            "status": self.state.get("status"),
            "datasets_total": len(datasets),
            "datasets_completed": completed,
            "total_expected_rows": total_expected,
            "total_committed_rows": total_committed,
            "progress_percent": round((total_committed / total_expected) * 100, 1) if total_expected else 100.0,
            "resume_attempts": int(self.state.get("resume_attempts", 0)),
            "timings": self.state.get("timings", {}),
        }

