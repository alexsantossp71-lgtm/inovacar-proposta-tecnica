"""Camadas territoriais públicas de Campinas para visualização de referência.

A camada UTB/UTR da Prefeitura é servida publicamente por ArcGIS FeatureServer.
Ela é exibida como referência de planejamento territorial, sem afirmar que cada
unidade seja um bairro legal ou que esteja validada para filtrar imóveis CAR.
"""
from __future__ import annotations

import json
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/v1/territory", tags=["Referências territoriais municipais"])

SOURCE_NAME = "Prefeitura de Campinas · Unidades Territoriais Básicas e Rurais (UTB/UTR)"
SOURCE_URL = (
    "https://services5.arcgis.com/dFCi4j751Fk5jtHP/ArcGIS/rest/services/"
    "PMC_UTB_UTR/FeatureServer/0"
)
METADATA_URL = (
    "https://services5.arcgis.com/dFCi4j751Fk5jtHP/ArcGIS/rest/services/"
    "PMC_UTB_UTR/FeatureServer"
)
SOURCE_REFERENCE = "Plano Diretor de Campinas; serviço ArcGIS público da Prefeitura"
SOURCE_SRID = 31983
TARGET_SRID = 4326
PAGE_SIZE = 1000
MAX_FEATURES = 2000
REQUIRED_FIELDS = {"FID", "UTB_SIGLA", "DENOMINACA", "DENSIDADE_"}


def _repair_mojibake(value: Any) -> Any:
    """Corrige texto UTF-8 interpretado como Latin-1 pelo serviço de origem."""
    if not isinstance(value, str) or not any(token in value for token in ("Ã", "Â", "â€")):
        return value
    try:
        repaired = value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value
    return repaired if repaired != value else value


def _arcgis_json(params: dict[str, Any], *, timeout: int = 20) -> dict[str, Any]:
    url = SOURCE_URL + "/query?" + urlencode(params)
    request = Request(url, headers={"User-Agent": "InovaCAR/1.0 (public territorial data)"})
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=503,
            detail="A camada territorial pública da Prefeitura está temporariamente indisponível.",
        ) from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="Resposta inválida do serviço territorial público.")
    if payload.get("error"):
        raise HTTPException(status_code=502, detail="O serviço territorial público retornou um erro.")
    return payload


def campinas_utb_utr() -> dict[str, Any]:
    """Consulta a camada pública completa; nunca retorna paginação parcial como total."""
    count_payload = _arcgis_json({
        "where": "1=1",
        "returnCountOnly": "true",
        "f": "json",
    })
    try:
        expected_count = int(count_payload["count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="O serviço territorial não informou uma contagem válida.") from exc
    if expected_count < 1 or expected_count > MAX_FEATURES:
        raise HTTPException(
            status_code=413,
            detail="A camada territorial excede o limite seguro de consulta; nenhum resultado parcial será exibido.",
        )

    features: list[dict[str, Any]] = []
    for offset in range(0, expected_count, PAGE_SIZE):
        payload = _arcgis_json({
            "where": "1=1",
            "outFields": "FID,UTB_SIGLA,DENOMINACA,DENSIDADE_",
            "returnGeometry": "true",
            "outSR": str(TARGET_SRID),
            "orderByFields": "FID ASC",
            "resultOffset": str(offset),
            "resultRecordCount": str(min(PAGE_SIZE, expected_count - offset)),
            "f": "geojson",
        })
        if payload.get("exceededTransferLimit"):
            raise HTTPException(
                status_code=502,
                detail="O serviço territorial sinalizou limite de transferência; a camada não será tratada como completa.",
            )
        batch = payload.get("features")
        if not isinstance(batch, list):
            raise HTTPException(status_code=502, detail="O serviço territorial não retornou feições GeoJSON.")
        for feature in batch:
            if not isinstance(feature, dict) or not isinstance(feature.get("geometry"), dict):
                raise HTTPException(status_code=502, detail="A camada territorial contém uma feição sem geometria válida.")
            properties = feature.get("properties")
            if not isinstance(properties, dict) or not REQUIRED_FIELDS.issubset(properties):
                raise HTTPException(status_code=502, detail="A camada territorial mudou de esquema; a importação foi interrompida.")
            geometry_type = feature["geometry"].get("type")
            if geometry_type not in {"Polygon", "MultiPolygon"}:
                raise HTTPException(status_code=502, detail="A camada territorial contém geometria não poligonal.")
            features.append({
                "type": "Feature",
                "id": properties.get("FID"),
                "geometry": feature["geometry"],
                "properties": {
                    "fid": properties.get("FID"),
                    "utb_code": _repair_mojibake(properties.get("UTB_SIGLA")),
                    "territorial_unit_name": _repair_mojibake(properties.get("DENOMINACA")),
                    "density_source_value": properties.get("DENSIDADE_"),
                    "municipality": "Campinas",
                    "uf": "SP",
                    "territorial_unit_type": "UTB_UTR",
                    "source_authority": "Prefeitura Municipal de Campinas",
                    "boundary_status": "planning_reference",
                    "validated_as_legal_neighborhood": False,
                    "usable_as_property_search_filter": False,
                },
            })
    if len(features) != expected_count:
        raise HTTPException(
            status_code=502,
            detail=f"Camada incompleta: serviço informou {expected_count} feições, mas retornou {len(features)}.",
        )

    return {
        "type": "FeatureCollection",
        "features": features,
        "dataset": {
            "source_name": SOURCE_NAME,
            "source_url": SOURCE_URL,
            "metadata_url": METADATA_URL,
            "source_reference": SOURCE_REFERENCE,
            "source_srid": SOURCE_SRID,
            "output_srid": TARGET_SRID,
            "retrieval": "live_public_arcgis_feature_service",
        },
        "coverage": {
            "municipality": "Campinas",
            "uf": "SP",
            "expected_count": expected_count,
            "returned_count": len(features),
            "complete": True,
            "authority_status": "municipal_planning_reference",
            "validated_as_legal_neighborhoods": False,
            "usable_as_property_search_filter": False,
        },
        "notice": (
            "Unidades Territoriais Básicas e Rurais da Prefeitura, para referência de planejamento. "
            "Não são automaticamente equivalentes a bairros oficiais e ainda não foram habilitadas "
            "como filtro de imóveis CAR."
        ),
    }


router.add_api_route(
    "/campinas/utb-utr",
    campinas_utb_utr,
    methods=["GET"],
    summary="Unidades Territoriais Básicas e Rurais de Campinas",
    description="Consulta camada pública da Prefeitura para visualização referencial, sem filtro fundiário.",
)
