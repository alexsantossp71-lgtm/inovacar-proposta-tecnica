"""Compara a referência distrital do IBGE com uma camada municipal fornecida.

Produz métricas geométricas reprodutíveis em SIRGAS 2000 / UTM 23S (EPSG:31983).
As métricas não constituem validação jurídica nem autorizam filtros territoriais.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import struct
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyproj import Transformer
from shapely import from_wkb
from shapely.ops import transform, unary_union

from app.import_ibge_districts import MUNICIPALITY_CODE, TARGET_DISTRICTS, normalize_district_code
from app.ingest import inspect_gpkg

METRIC_SRID = 31983
# A camada municipal histórica conhecida contém correspondentes somente para estes três polígonos.
COMPARISON_DISTRICTS = {code: TARGET_DISTRICTS[code] for code in ("10", "15", "20", "25", "30", "35")}


def _quoted(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _gpkg_wkb(value: Any):
    if not isinstance(value, (bytes, bytearray, memoryview)):
        return None
    blob = bytes(value)
    if len(blob) < 8 or blob[:2] != b"GP":
        raise ValueError("Geometria não contém cabeçalho GeoPackage Binary.")
    flags = blob[3]
    if flags & 0x10:
        return None
    envelope_code = (flags >> 1) & 0x07
    envelope_sizes = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}
    if envelope_code not in envelope_sizes:
        raise ValueError(f"Código de envelope GeoPackage inválido: {envelope_code}.")
    offset = 8 + envelope_sizes[envelope_code] * 8
    if len(blob) <= offset:
        raise ValueError("Geometria GeoPackage sem WKB.")
    return from_wkb(blob[offset:])


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_district_layer(
    path: str | Path,
    *,
    layer_name: str | None,
    code_field: str,
    name_field: str | None = None,
    code_mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    file = Path(path).expanduser().resolve()
    if not file.is_file() or file.suffix.casefold() != ".gpkg":
        raise ValueError(f"Arquivo GeoPackage inexistente ou inválido: {file}")

    layers = inspect_gpkg(file)
    candidates = []
    for layer in layers:
        if layer_name and layer["table_name"] != layer_name:
            continue
        table = _quoted(layer["table_name"])
        with sqlite3.connect(f"file:{file.as_posix()}?mode=ro", uri=True) as con:
            columns = {
                str(row[1]) for row in con.execute(f"PRAGMA table_info({table})").fetchall()
            }
        if code_field in columns and layer.get("geometry_column"):
            if name_field and name_field not in columns:
                raise ValueError(f"Campo de nome não encontrado: {name_field}")
            candidates.append({**layer, "columns": columns})

    if len(candidates) != 1:
        raise ValueError(
            f"Esperada exatamente uma camada com o campo {code_field!r} e geometria; "
            f"encontradas {len(candidates)}. Informe a camada e os campos corretos."
        )

    layer = candidates[0]
    srid = layer.get("geometry_srs_id") or layer.get("contents_srs_id")
    if not isinstance(srid, int) or srid <= 0:
        raise ValueError(f"A camada {layer['table_name']} não declara SRID positivo.")
    table = _quoted(layer["table_name"])
    geom_col = _quoted(layer["geometry_column"])
    code_col = _quoted(code_field)
    select = [code_col]
    if name_field:
        select.append(_quoted(name_field))
    select.append(geom_col)

    grouped = defaultdict(list)
    names = defaultdict(set)
    with sqlite3.connect(f"file:{file.as_posix()}?mode=ro", uri=True) as con:
        for row in con.execute(f"SELECT {', '.join(select)} FROM {table}"):
            raw_code = str(row[0] or "").strip()
            mapped_code = None
            if code_mapping:
                mapped_code = code_mapping.get(raw_code)
                if mapped_code is None:
                    mapped_code = code_mapping.get(raw_code.casefold())
            code = normalize_district_code(mapped_code if mapped_code is not None else raw_code)
            if code not in COMPARISON_DISTRICTS:
                continue
            name = row[1] if name_field else None
            geometry_value = row[2] if name_field else row[1]
            geometry = _gpkg_wkb(geometry_value)
            if geometry is None or geometry.is_empty:
                raise ValueError(
                    f"Geometria ausente para o distrito {code} na camada {layer['table_name']}."
                )
            if not geometry.is_valid:
                raise ValueError(
                    f"Geometria inválida para o distrito {code}: {geometry.is_valid}."
                )
            if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
                raise ValueError(
                    f"Tipo de geometria não poligonal para o distrito {code}: {geometry.geom_type}."
                )
            grouped[code].append(geometry)
            if name is not None and str(name).strip():
                names[code].add(str(name).strip())

    missing = sorted(set(COMPARISON_DISTRICTS) - set(grouped))
    if missing:
        raise ValueError(
            f"Camada {layer['table_name']} sem os códigos distritais necessários: {missing}."
        )

    dissolved = {code: unary_union(grouped[code]) for code in COMPARISON_DISTRICTS}
    return {
        "path": str(file),
        "sha256": _sha256(file),
        "layer": layer["table_name"],
        "geometry_column": layer["geometry_column"],
        "srid": srid,
        "code_field": code_field,
        "name_field": name_field,
        "code_mapping": code_mapping or {},
        "municipality_code": MUNICIPALITY_CODE,
        "features_by_district": {key: len(value) for key, value in grouped.items()},
        "names_by_district": {key: sorted(value) for key, value in names.items()},
        "geometries": dissolved,
    }


def _district_metrics(ibge_m, municipal_m) -> dict[str, float]:
    if not ibge_m.is_valid or not municipal_m.is_valid:
        raise ValueError("Geometria inválida no CRS projetado de comparação.")
    intersection_area = ibge_m.intersection(municipal_m).area
    union_area = ibge_m.union(municipal_m).area
    symmetric_difference_area = ibge_m.symmetric_difference(municipal_m).area
    ibge_area = ibge_m.area
    municipal_area = municipal_m.area
    return {
        "ibge_area_ha": ibge_area / 10_000,
        "municipal_area_ha": municipal_area / 10_000,
        "municipal_minus_ibge_area_percent": (
            ((municipal_area - ibge_area) / ibge_area) * 100 if ibge_area else 0.0
        ),
        "intersection_over_union": intersection_area / union_area if union_area else 0.0,
        "symmetric_difference_ha": symmetric_difference_area / 10_000,
        "symmetric_difference_percent_of_union": (
            (symmetric_difference_area / union_area) * 100 if union_area else 0.0
        ),
        "hausdorff_distance_m": ibge_m.hausdorff_distance(municipal_m),
    }


def compare_district_boundaries(
    ibge_path: str | Path,
    municipal_path: str | Path,
    *,
    municipal_layer: str | None,
    municipal_code_field: str,
    municipal_name_field: str | None = None,
    municipal_code_mapping: dict[str, str] | None = None,
    ibge_layer: str = "SP_distritos_CD2022",
    ibge_code_field: str = "CD_DIST",
) -> dict[str, Any]:
    """Calcula diferenças por código; não classifica nenhum limite como juridicamente aprovado."""
    ibge = _load_district_layer(
        ibge_path,
        layer_name=ibge_layer,
        code_field=ibge_code_field,
        name_field="NM_DIST",
    )
    municipal = _load_district_layer(
        municipal_path,
        layer_name=municipal_layer,
        code_field=municipal_code_field,
        name_field=municipal_name_field,
        code_mapping=municipal_code_mapping,
    )
    transformer = Transformer.from_crs(
        f"EPSG:{ibge['srid']}", f"EPSG:{METRIC_SRID}", always_xy=True
    )
    municipal_transformer = Transformer.from_crs(
        f"EPSG:{municipal['srid']}", f"EPSG:{METRIC_SRID}", always_xy=True
    )
    # A métrica usa um CRS projetado único, preservando o datum SIRGAS 2000.
    results = []
    for code, config in COMPARISON_DISTRICTS.items():
        ibge_geom = ibge["geometries"][code]
        municipal_geom = municipal["geometries"][code]
        ibge_m = transform(transformer.transform, ibge_geom)
        municipal_m = transform(municipal_transformer.transform, municipal_geom)
        metrics = _district_metrics(ibge_m, municipal_m)
        results.append({
            "district_code": code,
            "district_name": config["label"],
            "ibge_source_names": ibge["names_by_district"].get(code, []),
            "municipal_source_names": municipal["names_by_district"].get(code, []),
            "ibge_feature_parts": ibge["features_by_district"][code],
            "municipal_feature_parts": municipal["features_by_district"][code],
            **metrics,
        })

    return {
        "comparison_status": "metrics_only_pending_authority_and_legal_review",
        "property_filter_approved": False,
        "municipality": "Campinas",
        "municipality_ibge_code": MUNICIPALITY_CODE,
        "metric_crs": f"EPSG:{METRIC_SRID}",
        "ibge_source": {key: value for key, value in ibge.items() if key != "geometries"},
        "municipal_reference_source": {
            key: value for key, value in municipal.items() if key != "geometries"
        },
        "districts": results,
        "notice": (
            "As métricas quantificam diferenças entre duas geometrias fornecidas. "
            "Não certificam vigência, autoridade, interpretação legal ou adequação cadastral da camada municipal."
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compara polígonos de referência IBGE com limites municipais de Campinas."
    )
    parser.add_argument("--ibge-arquivo", required=True)
    parser.add_argument("--municipal-arquivo", required=True)
    parser.add_argument("--ibge-camada", default="SP_distritos_CD2022")
    parser.add_argument("--ibge-campo-codigo", default="CD_DIST")
    parser.add_argument("--municipal-camada", default=None)
    parser.add_argument("--municipal-campo-codigo", required=True)
    parser.add_argument("--municipal-campo-nome", default=None)
    parser.add_argument(
        "--municipal-mapeamento-json",
        default=None,
        help="JSON com mapeamento explícito do código municipal para o código IBGE (ex.: {\"SO\":\"25\"}).",
    )
    parser.add_argument("--saida", default=None)
    args = parser.parse_args()

    code_mapping = None
    if args.municipal_mapeamento_json:
        code_mapping = json.loads(
            Path(args.municipal_mapeamento_json).expanduser().read_text(encoding="utf-8")
        )
        if not isinstance(code_mapping, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in code_mapping.items()
        ):
            raise ValueError("--municipal-mapeamento-json deve conter um objeto de strings.")
        invalid_codes = [
            value for value in code_mapping.values()
            if normalize_district_code(value) not in COMPARISON_DISTRICTS
        ]
        if invalid_codes:
            raise ValueError(f"Mapeamento contém códigos IBGE fora dos distritos-alvo: {invalid_codes}")

    report = compare_district_boundaries(
        args.ibge_arquivo,
        args.municipal_arquivo,
        municipal_layer=args.municipal_camada,
        municipal_code_field=args.municipal_campo_codigo,
        municipal_name_field=args.municipal_campo_nome,
        municipal_code_mapping=code_mapping,
        ibge_layer=args.ibge_camada,
        ibge_code_field=args.ibge_campo_codigo,
    )
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.saida:
        output = Path(args.saida).expanduser()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(rendered, encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
