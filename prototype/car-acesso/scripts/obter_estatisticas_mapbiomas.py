#!/usr/bin/env python3
"""Baixa e inspeciona, sem importar, o XLSX municipal da Coleção 11 do MapBiomas.

O arquivo é tratado como entrada não confiável: não é extraído no disco, os
membros ZIP são validados e limites de tamanho/razão de compressão são aplicados.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree as ET

SOURCE_PAGE = "https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/"
SOURCE_URL = "https://drive.google.com/uc?export=download&id=1otOqymHuixvkRGVl65zTTNyfaHo46Gqk"
EXPECTED_FILENAME = "MAPBIOMAS_BRAZIL-COL.11-BIOME_STATE_MUNICIPALITY.zip"
MAX_DOWNLOAD_BYTES = 1_000_000_000
MAX_UNCOMPRESSED_BYTES = 2_000_000_000
MAX_COMPRESSION_RATIO = 250
CHUNK_SIZE = 1024 * 1024

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL_DOC = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_REL_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"


class AcquisitionError(RuntimeError):
    pass


def download_file(url: str, destination: Path) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "CAR-Acesso-public-data-ingestor/1.0"})
    digest = hashlib.sha256()
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=90) as response, temporary.open("wb") as output:
            content_type = (response.headers.get("Content-Type") or "").lower()
            if "text/html" in content_type:
                raise AcquisitionError("O servidor retornou HTML em vez do ZIP; o Google Drive pode exigir confirmação.")
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise AcquisitionError(f"Download excedeu o limite de {MAX_DOWNLOAD_BYTES} bytes.")
                digest.update(chunk)
                output.write(chunk)
        if total < 4:
            raise AcquisitionError("Resposta vazia ou pequena demais para ser um ZIP.")
        with temporary.open("rb") as downloaded:
            if downloaded.read(4)[:2] != b"PK":
                raise AcquisitionError("O conteúdo baixado não tem assinatura ZIP; arquivo rejeitado.")
        temporary.replace(destination)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        temporary.unlink(missing_ok=True)
        raise AcquisitionError(f"Falha no download: {exc}") from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return {"bytes": total, "sha256": digest.hexdigest()}


def _safe_members(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    members = archive.infolist()
    total = 0
    for member in members:
        name = member.filename.replace("\\", "/")
        if name.startswith("/") or ".." in name.split("/") or member.flag_bits & 0x1:
            raise AcquisitionError(f"Membro ZIP inseguro ou criptografado: {member.filename!r}")
        total += member.file_size
        if member.file_size and member.compress_size == 0:
            raise AcquisitionError(f"Tamanho compactado inválido: {member.filename!r}")
        if member.compress_size and member.file_size / member.compress_size > MAX_COMPRESSION_RATIO:
            raise AcquisitionError(f"Razão de compressão suspeita: {member.filename!r}")
    if total > MAX_UNCOMPRESSED_BYTES:
        raise AcquisitionError("Conteúdo descompactado excede o limite de segurança.")
    names = {item.filename for item in members}
    required = {"[Content_Types].xml", "xl/workbook.xml", "xl/_rels/workbook.xml.rels"}
    missing = required - names
    if missing:
        raise AcquisitionError(f"Não é um XLSX válido; faltam membros: {sorted(missing)}")
    return members


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    try:
        stream = archive.open("xl/sharedStrings.xml")
    except KeyError:
        return []
    values: list[str] = []
    with stream:
        for _, element in ET.iterparse(stream, events=("end",)):
            if element.tag == NS_MAIN + "si":
                values.append("".join(node.text or "" for node in element.iter() if node.tag == NS_MAIN + "t"))
                element.clear()
    return values


def inspect_xlsx(path: Path) -> dict:
    try:
        with zipfile.ZipFile(path) as archive:
            members = _safe_members(archive)
            shared = _shared_strings(archive)
            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            relationships = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            targets = {
                item.attrib["Id"]: item.attrib["Target"]
                for item in relationships.findall(NS_REL_PKG + "Relationship")
            }
            sheets = []
            for sheet in workbook.findall(f".//{NS_MAIN}sheet"):
                relation_id = sheet.attrib.get(NS_REL_DOC + "id")
                target = targets.get(relation_id or "")
                if not target:
                    raise AcquisitionError(f"Relacionamento ausente para a planilha {sheet.attrib.get('name')!r}.")
                member_path = posixpath.normpath(posixpath.join("xl", target))
                if member_path not in {item.filename for item in members}:
                    raise AcquisitionError(f"XML da planilha não encontrado: {member_path}")
                with archive.open(member_path) as stream:
                    root = ET.parse(stream).getroot()
                dimension = root.find(f"{NS_MAIN}dimension")
                preview = []
                for row in root.findall(f".//{NS_MAIN}sheetData/{NS_MAIN}row")[:5]:
                    cells = []
                    for cell in row.findall(NS_MAIN + "c"):
                        value = cell.find(NS_MAIN + "v")
                        text = value.text if value is not None else ""
                        if cell.attrib.get("t") == "s" and text:
                            index = int(text)
                            text = shared[index] if index < len(shared) else ""
                        elif cell.attrib.get("t") == "inlineStr":
                            text = "".join(node.text or "" for node in cell.iter() if node.tag == NS_MAIN + "t")
                        cells.append({"cell": cell.attrib.get("r"), "value": text})
                    preview.append(cells)
                sheets.append({
                    "name": sheet.attrib.get("name"),
                    "state": sheet.attrib.get("state", "visible"),
                    "dimension": dimension.attrib.get("ref") if dimension is not None else None,
                    "preview_first_5_rows": preview,
                })
            if not sheets:
                raise AcquisitionError("O XLSX não contém planilhas.")
            return {"sheet_count": len(sheets), "sheets": sheets}
    except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError) as exc:
        raise AcquisitionError(f"Arquivo ZIP/XLSX inválido: {exc}") from exc


def build_manifest(path: Path, download: dict, inspection: dict, source_url: str) -> dict:
    return {
        "dataset": "mapbiomas_collection_11_municipal_statistics",
        "filename": path.name,
        "source_organization": "Projeto MapBiomas",
        "official_source_page": SOURCE_PAGE,
        "download_url": source_url,
        "source_version": "Coleção 11 · versão v1 publicada em 12/08/2026; validar período e estrutura no arquivo",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "bytes": download["bytes"],
        "sha256": download["sha256"],
        "xlsx_inspection": inspection,
        "ingestion_status": "not_ingested",
        "limitations": [
            "O arquivo é hospedado no Google Drive; o link de download está publicado na página oficial do MapBiomas.",
            "A página oficial identifica a tabela como Coleção 11, versão v1 publicada em 12/08/2026; validar metadados internos do arquivo antes de ingestão.",
            "Nenhuma linha foi carregada no PostGIS ou no BI por este comando.",
            "Validar código IBGE 3509502, duplicidade por bioma, unidades, anos e legenda antes de importar.",
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=SOURCE_URL, help="URL pública direta do arquivo ZIP.")
    parser.add_argument("--output", type=Path, default=Path("data/external") / EXPECTED_FILENAME)
    args = parser.parse_args(argv)
    try:
        downloaded = download_file(args.url, args.output)
        inspection = inspect_xlsx(args.output)
        manifest = build_manifest(args.output, downloaded, inspection, args.url)
        manifest_path = args.output.with_suffix(args.output.suffix + ".manifest.json")
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except AcquisitionError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({
        "status": "downloaded_and_inspected_not_ingested",
        "file": str(args.output),
        "manifest": str(manifest_path),
        "bytes": downloaded["bytes"],
        "sha256": downloaded["sha256"],
        "sheets": [{"name": item["name"], "dimension": item["dimension"]} for item in inspection["sheets"]],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
