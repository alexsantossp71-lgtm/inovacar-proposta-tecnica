"""Baixa, valida e importa a malha oficial de distritos do IBGE (Censo 2022).

A camada resultante é referência estatística de 2022. Não a habilita automaticamente
como limite administrativo vigente nem como filtro de imóveis.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen


SOURCE_NAME = "IBGE · Malha de Distritos · Censo Demográfico 2022"
SOURCE_URL = (
    "https://geoftp.ibge.gov.br/organizacao_do_territorio/"
    "malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/"
    "censo_2022/distritos/gpkg/UF/SP/SP_distritos_CD2022.gpkg"
)
# Espelho oficial do FTP do IBGE. Usado somente se o GeoFTP principal falhar.
SOURCE_URL_FALLBACKS = (
    "https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/"
    "malha_com_atributos/distritos/gpkg/UF/SP/SP_distritos_CD2022.gpkg",
)
# Cópia anexada pelo responsável do projeto em um GitHub Release; o SHA-256 é fixado
# para impedir que um arquivo diferente seja aceito como espelho da malha publicada.
SOURCE_URL_GITHUB_RELEASE = (
    "https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/download/"
    "ibge-distritos-sp-censo-2022-v1/SP_distritos_CD2022.gpkg"
)
SOURCE_URL_GITHUB_RELEASE_SHA256 = "128ebbe89dee6252a9366e49e40680a7e858c9cbd795b4a0ea79b8bca7ed867b"
SOURCE_URLS = (SOURCE_URL, *SOURCE_URL_FALLBACKS, SOURCE_URL_GITHUB_RELEASE)
SOURCE_VERSION = "Censo Demográfico 2022 · malha distrital por UF · SP"
DEFAULT_RELATIVE_PATH = Path("data") / "originais" / "ibge" / "SP_distritos_CD2022.gpkg"
MUNICIPALITY_CODE = "3509502"

# Códigos observados nos descritivos cartográficos oficiais do Censo 2022.
# "Souzas" aparece em produtos históricos; "Sousas" é alias de busca/apresentação.
TARGET_DISTRICTS: dict[str, dict[str, Any]] = {
    "05": {
        "label": "Campinas",
        "aliases": [],
        "name_tokens": ["campinas"],
    },
    "10": {
        "label": "Barão Geraldo",
        "aliases": ["Barao Geraldo"],
        "name_tokens": ["baraogeraldo"],
    },
    "15": {
        "label": "Joaquim Egídio",
        "aliases": ["Joaquim Egidio"],
        "name_tokens": ["joaquimegidio"],
    },
    "20": {
        "label": "Nova Aparecida",
        "aliases": [],
        "name_tokens": ["novaaparecida"],
    },
    "25": {
        "label": "Sousas",
        "aliases": ["Souzas"],
        "name_tokens": ["sousas", "souzas"],
    },
    "30": {
        "label": "Ouro Verde",
        "aliases": [],
        "name_tokens": ["ouroverde"],
    },
    "35": {
        "label": "Campo Grande",
        "aliases": [],
        "name_tokens": ["campogrande"],
    },
}


def _digits(value: Any) -> str:
    return "".join(re.findall(r"\d", str(value or "")))


def normalize_district_code(value: Any) -> str | None:
    """Aceita o código distrital curto (05/10/15/20/25/30/35) ou geocódigo completo."""
    digits = _digits(value)
    if len(digits) == 2:
        return digits
    if len(digits) >= 9:
        return digits[-2:]
    return None


def normalize_name(value: Any) -> str:
    raw = unicodedata.normalize("NFKD", str(value or ""))
    without_accents = "".join(char for char in raw if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]", "", without_accents.casefold())


def _layer_columns(path: Path, table_name: str) -> tuple[set[str], str | None]:
    uri = f"file:{path.as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as con:
        columns = {
            str(row[1]).casefold()
            for row in con.execute(f'PRAGMA table_info("{table_name.replace(chr(34), chr(34)*2)}")').fetchall()
        }
        geometry_row = con.execute(
            "SELECT column_name FROM gpkg_geometry_columns WHERE table_name = ?",
            (table_name,),
        ).fetchone()
    return columns, str(geometry_row[0]) if geometry_row else None


def validate_ibge_district_gpkg(path: str | Path) -> dict[str, Any]:
    """Valida integridade, campos e presença dos sete distritos de Campinas."""
    file = Path(path).expanduser().resolve()
    if not file.is_file() or file.suffix.casefold() != ".gpkg":
        raise ValueError("O arquivo da malha do IBGE deve existir e ter extensão .gpkg.")

    # DuckDB/ingest só é necessário no comando administrativo, não no runtime Vercel/PostGIS.
    from app.ingest import inspect_gpkg

    layers = inspect_gpkg(file)
    candidates: list[dict[str, Any]] = []
    for layer in layers:
        columns, geometry_column = _layer_columns(file, layer["table_name"])
        required = {"cd_mun", "cd_dist", "nm_dist"}
        if required.issubset(columns) and geometry_column:
            candidates.append({**layer, "geometry_column": geometry_column, "columns_casefold": columns})

    if len(candidates) != 1:
        raise ValueError(
            "Esperada exatamente uma camada vetorial com CD_MUN, CD_DIST, NM_DIST e geometria; "
            f"encontradas {len(candidates)}."
        )

    layer = candidates[0]
    srid = layer.get("geometry_srs_id") or layer.get("contents_srs_id")
    geometry_type = str(layer.get("geometry_type") or "").upper()
    if not isinstance(srid, int) or srid <= 0:
        raise ValueError("A camada distrital precisa declarar um SRID positivo.")
    if geometry_type not in {"POLYGON", "MULTIPOLYGON"}:
        raise ValueError(f"Tipo geométrico não poligonal na camada distrital: {geometry_type or 'indefinido'}.")
    table_name = layer["table_name"]
    geometry_column = layer["geometry_column"]
    uri = f"file:{file.as_posix()}?mode=ro"
    escaped_table = '"' + table_name.replace('"', '""') + '"'
    with sqlite3.connect(uri, uri=True) as con:
        con.row_factory = sqlite3.Row
        actual = {
            str(row[1]).casefold(): str(row[1])
            for row in con.execute(f"PRAGMA table_info({escaped_table})").fetchall()
        }
        mun_field = actual["cd_mun"]
        district_field = actual["cd_dist"]
        name_field = actual["nm_dist"]
        geom_field = actual[geometry_column.casefold()]
        rows = con.execute(
            f"""
            SELECT CAST("{mun_field}" AS TEXT) AS municipality_code,
                   CAST("{district_field}" AS TEXT) AS district_code,
                   CAST("{name_field}" AS TEXT) AS district_name,
                   COUNT(*) AS feature_count,
                   SUM(CASE WHEN "{geom_field}" IS NULL THEN 1 ELSE 0 END) AS null_geometries
            FROM {escaped_table}
            WHERE CAST("{mun_field}" AS TEXT) = ?
            GROUP BY "{district_field}", "{name_field}"
            """,
            [MUNICIPALITY_CODE],
        ).fetchall()

    found: dict[str, dict[str, Any]] = {}
    for row in rows:
        code = normalize_district_code(row["district_code"])
        if code not in TARGET_DISTRICTS:
            continue
        config = TARGET_DISTRICTS[code]
        normalized_name = normalize_name(row["district_name"])
        if not any(token in normalized_name for token in config["name_tokens"]):
            raise ValueError(
                f"Nome incompatível para CD_DIST={code}: {row['district_name']!r}; "
                f"esperado um dos aliases {config['aliases'] + [config['label']]!r}."
            )
        if int(row["null_geometries"] or 0) > 0:
            raise ValueError(f"Há geometrias nulas no distrito {row['district_name']}.")
        found[code] = {
            "district_code": code,
            "district_name": row["district_name"],
            "feature_count": int(row["feature_count"]),
        }

    missing = sorted(set(TARGET_DISTRICTS) - set(found))
    if missing:
        raise ValueError(
            "A malha do IBGE não contém todos os distritos-alvo de Campinas: "
            + ", ".join(missing)
        )

    return {
        "file": str(file),
        "file_size_bytes": file.stat().st_size,
        "layer": layer["table_name"],
        "geometry_column": geometry_column,
        "srid": srid,
        "municipality_code": MUNICIPALITY_CODE,
        "districts": [found[code] for code in sorted(found)],
        "validation_status": "schema_and_target_codes_verified",
        "administrative_status": "reference_only_2022_not_current_law_validation",
    }


def download_ibge_district_gpkg(
    destination: str | Path,
    *,
    force: bool = False,
    timeout: int = 90,
) -> dict[str, Any]:
    """Baixa o GeoPackage de 18 MB, preserva o arquivo anterior e valida a cópia."""
    target = Path(destination).expanduser().resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and not force:
        validation = validate_ibge_district_gpkg(target)
        return {**validation, "downloaded": False}

    # Preserve the .gpkg suffix because the validator rejects other extensions.
    temporary = target.with_name(f"{target.stem}.download{target.suffix}")
    errors: list[str] = []
    for source_url in SOURCE_URLS:
        request = Request(source_url, headers={"User-Agent": "InovaCAR/1.0 (open-data ingestion)"})
        try:
            with urlopen(request, timeout=timeout) as response, temporary.open("wb") as output:
                expected_length = response.headers.get("Content-Length")
                shutil.copyfileobj(response, output, length=1024 * 1024)
            actual_size = temporary.stat().st_size
            if expected_length and actual_size != int(expected_length):
                raise ValueError(
                    f"Download incompleto do IBGE: esperado {expected_length} bytes, recebido {actual_size}."
                )
            if actual_size < 1_000_000:
                raise ValueError("Download do IBGE muito pequeno; arquivo incompleto ou resposta HTML.")
            digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
            if (
                source_url == SOURCE_URL_GITHUB_RELEASE
                and digest != SOURCE_URL_GITHUB_RELEASE_SHA256
            ):
                raise ValueError(
                    "SHA-256 do GeoPackage anexado ao GitHub Release não confere: "
                    f"esperado {SOURCE_URL_GITHUB_RELEASE_SHA256}, recebido {digest}."
                )
            validation = validate_ibge_district_gpkg(temporary)
            temporary.replace(target)
            return {
                **validation,
                "file": str(target),
                "downloaded": True,
                "download_url": source_url,
                "sha256": digest,
            }
        except (URLError, TimeoutError, OSError, ValueError, sqlite3.Error) as exc:
            temporary.unlink(missing_ok=True)
            errors.append(f"{source_url}: {exc}")

    raise RuntimeError(
        "Não foi possível baixar e validar a malha distrital do IBGE em nenhuma fonte oficial. "
        + " | ".join(errors)
    )


def import_ibge_districts(
    file_path: str | Path,
    *,
    source_url: str = SOURCE_URL,
    source_license: str = "Dados públicos do IBGE; confirmar termos de redistribuição aplicáveis.",
) -> dict[str, Any]:
    """Valida e ingere somente a camada distrital que contém os campos oficiais."""
    validation = validate_ibge_district_gpkg(file_path)
    from app.ingest import DEFAULT_NOTES, ingest_gpkg

    notes = (
        DEFAULT_NOTES
        + " REFERÊNCIA TERRITORIAL 2022: divisões distritais do Censo Demográfico 2022. "
        + "Uso apenas como camada estatística de referência; não habilitar como limite administrativo "
        + "vigente nem como recorte automático de imóveis sem confronto com a legislação municipal."
    )
    imported = ingest_gpkg(
        file_path,
        source_name=SOURCE_NAME,
        source_url=source_url,
        source_license=source_license,
        source_version=SOURCE_VERSION,
        notes=notes,
        include_layers=[validation["layer"]],
    )
    if len(imported) != 1:
        raise RuntimeError("A ingestão deveria produzir exatamente um conjunto distrital.")
    dataset = imported[0]
    return {
        "validation": validation,
        "dataset": dataset,
        "postgis_migration_command": (
            f"python -m app.migrate_postgis --dataset {dataset['dataset_id']} --skip-prepare"
        ),
        "notice": (
            "Os polígonos ainda precisam ser comparados com a legislação municipal vigente. "
            "A importação não habilita recorte de CAR por distrito."
        ),
    }


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description="Baixa e importa a malha de distritos do IBGE Censo 2022 para referência territorial."
    )
    parser.add_argument("--arquivo", default=str(project_root / DEFAULT_RELATIVE_PATH))
    parser.add_argument("--force-download", action="store_true")
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    path = Path(args.arquivo).expanduser().resolve()
    if not args.skip_download:
        download = download_ibge_district_gpkg(path, force=args.force_download)
    else:
        download = {"downloaded": False, **validate_ibge_district_gpkg(path)}

    if args.check_only:
        print(json.dumps(download, ensure_ascii=False, indent=2))
        return
    result = import_ibge_districts(path, source_url=download.get("download_url") or SOURCE_URL)
    result["download"] = download
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
