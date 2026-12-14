"""Mapa inicial e escopo geográfico inferido pela cobertura local disponível."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query

from app.sicar_arcgis import fetch_property_perimeters

router = APIRouter(prefix="/api/v1/coverage", tags=["Cobertura territorial"])

DEFAULT_MUNICIPALITY = "Campinas"
DEFAULT_UF = "SP"
PAGE_SIZE = 1000
MAX_FEATURES = 10000


@router.get("/map")
def coverage_map(
    municipality: str = Query(default=DEFAULT_MUNICIPALITY, min_length=2, max_length=80),
    uf: str = Query(default=DEFAULT_UF, min_length=2, max_length=2),
) -> dict[str, Any]:
    """Carrega os perímetros disponíveis para o mapa inicial, sem fingir completude."""
    features: list[dict[str, Any]] = []
    matched: int | None = None
    source = None
    offset = 0
    while offset < MAX_FEATURES:
        page = fetch_property_perimeters(
            municipality, uf=uf, limit=PAGE_SIZE, offset=offset, timeout=12
        )
        source = page.get("source")
        if isinstance(page.get("number_matched"), int):
            matched = page["number_matched"]
        batch = page.get("features") or []
        features.extend(batch)
        if not batch or len(features) >= MAX_FEATURES:
            break
        if matched is not None and len(features) >= matched:
            break
        offset += len(batch)
    complete = matched is not None and len(features) >= matched
    return {
        "type": "FeatureCollection",
        "features": features,
        "coverage": {
            "municipality": municipality,
            "uf": uf,
            "scope": "municipality",
            "source": source,
            "matched_count": matched,
            "returned_count": len(features),
            "complete": complete,
            "truncated": not complete,
            "limit": MAX_FEATURES,
        },
        "notice": (
            "Mapa inicial com perímetros CAR declarados disponíveis na fonte consultada. "
            "A contagem da fonte e a quantidade de geometrias carregadas são informadas separadamente. "
            "CAR não comprova propriedade, posse ou regularidade ambiental."
        ),
    }
