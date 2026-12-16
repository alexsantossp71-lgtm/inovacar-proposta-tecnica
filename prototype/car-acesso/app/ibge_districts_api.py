"""Exibição de referência dos sete distritos IBGE de Campinas (Censo 2022).

Esta rota é deliberadamente informativa: não torna os polígonos filtros legais
nem afirma que a divisão estatística substitua a legislação municipal vigente.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from shapely.geometry import mapping, shape
from shapely.ops import unary_union

from app.import_ibge_districts import (
    MUNICIPALITY_CODE,
    SOURCE_NAME,
    TARGET_DISTRICTS,
    normalize_district_code,
)
from app.postgis import query_features
from app.postgis_api import _catalog as postgis_catalog

router = APIRouter(prefix="/api/v1/territory", tags=["Referências territoriais IBGE"])

MAX_DISTRICT_FEATURES = 500


def _find_district_dataset() -> tuple[dict[str, Any], dict[str, str]]:
    datasets = postgis_catalog()
    candidates: list[tuple[dict[str, Any], dict[str, str]]] = []
    for dataset in datasets:
        if (
            dataset.get("source_name") != SOURCE_NAME
            or dataset.get("source_version") != "Censo Demográfico 2022 · malha distrital por UF · SP"
            or not dataset.get("geometry_column")
            or not isinstance(dataset.get("srs_id"), int)
            or dataset.get("srs_id") <= 0
        ):
            continue
        columns = {
            str(item.get("name", "")).casefold(): str(item.get("name", ""))
            for item in (dataset.get("columns") or [])
            if isinstance(item, dict)
        }
        if {"cd_mun", "cd_dist", "nm_dist"}.issubset(columns):
            candidates.append((dataset, columns))
    if not candidates:
        raise HTTPException(
            status_code=404,
            detail="A malha distrital do IBGE Censo 2022 ainda não foi importada e migrada para o PostGIS.",
        )
    if len(candidates) > 1:
        raise HTTPException(
            status_code=409,
            detail="Há mais de uma camada distrital do IBGE no PostGIS; a fonte precisa ser desambiguada no catálogo.",
        )
    return candidates[0]


@router.get("/campinas/districts")
def campinas_ibge_districts() -> dict[str, Any]:
    dataset, columns = _find_district_dataset()
    code_field = columns["cd_mun"]
    try:
        result = query_features(
            str(dataset["dataset_id"]),
            filters={code_field: MUNICIPALITY_CODE},
            limit=MAX_DISTRICT_FEATURES,
            offset=0,
            include_geometry=True,
            target_srid=4326,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Não foi possível consultar a malha distrital do IBGE no PostGIS.") from exc

    if int(result.get("total") or 0) > MAX_DISTRICT_FEATURES:
        raise HTTPException(
            status_code=413,
            detail="A malha retornou mais feições distritais do que o limite de consulta permite; não será exibida uma página parcial como se fosse completa.",
        )

    grouped: dict[str, list[dict[str, Any]]] = {}
    source_names: dict[str, set[str]] = {}
    for record in result.get("records") or []:
        properties = record.get("properties") or {}
        code = normalize_district_code(properties.get(columns["cd_dist"]))
        if code not in TARGET_DISTRICTS:
            continue
        geometry = record.get("geometry")
        if not isinstance(geometry, dict):
            continue
        try:
            parsed = shape(geometry)
            if parsed.is_empty:
                continue
        except Exception:
            continue
        grouped.setdefault(code, []).append(parsed)
        source_name = str(properties.get(columns["nm_dist"]) or "").strip()
        if source_name:
            source_names.setdefault(code, set()).add(source_name)

    features = []
    for code in sorted(TARGET_DISTRICTS):
        geometries = grouped.get(code) or []
        if not geometries:
            continue
        merged = unary_union(geometries)
        config = TARGET_DISTRICTS[code]
        features.append({
            "type": "Feature",
            "geometry": mapping(merged),
            "properties": {
                "municipality_code": MUNICIPALITY_CODE,
                "municipality_name": "Campinas",
                "district_code": code,
                "district_geocode": f"{MUNICIPALITY_CODE}{code}",
                "district_name": config["label"],
                "source_district_names": sorted(source_names.get(code) or []),
                "aliases": config["aliases"],
                "reference_year": 2022,
                "boundary_authority": "IBGE",
                "boundary_status": "reference_only",
                "validated_for_current_municipal_law": False,
            },
        })

    found_codes = {feature["properties"]["district_code"] for feature in features}
    missing_codes = sorted(set(TARGET_DISTRICTS) - found_codes)
    return {
        "type": "FeatureCollection",
        "dataset": {
            "dataset_id": dataset.get("dataset_id"),
            "source_name": SOURCE_NAME,
            "source_url": dataset.get("source_url"),
            "source_version": dataset.get("source_version"),
            "captured_at": dataset.get("captured_at"),
            "srid": dataset.get("srs_id"),
        },
        "features": features,
        "coverage": {
            "municipality_code": MUNICIPALITY_CODE,
            "reference_year": 2022,
            "district_codes_requested": sorted(TARGET_DISTRICTS),
            "district_codes_returned": sorted(found_codes),
            "missing_district_codes": missing_codes,
            "complete_for_requested_districts": not missing_codes,
            "authority_status": "statistical_reference_only",
            "usable_as_property_search_filter": False,
        },
        "notice": (
            "Limites estatísticos de referência do IBGE para 2022. Antes de utilizá-los para recortar imóveis, "
            "é obrigatório confrontar os polígonos com a legislação municipal vigente e registrar a validação."
        ),
    }
