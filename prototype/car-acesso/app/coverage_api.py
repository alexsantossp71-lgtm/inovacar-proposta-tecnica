"""Mapa inicial e escopo geográfico inferido pela cobertura local disponível."""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.search_intent_api import _catalog
from app.sicar_arcgis import fetch_property_perimeters, resolve_municipality_uf

router = APIRouter(prefix="/api/v1/coverage", tags=["Cobertura territorial"])

MAX_FEATURES = 10000
DEFAULT_PAGE_SIZE = 500


def _infer_single_municipality() -> tuple[str, str]:
    catalog = _catalog()
    if not catalog.get("available"):
        raise HTTPException(status_code=503, detail="Catálogo territorial indisponível; não é seguro inferir a abrangência do mapa.")
    sources = catalog.get("concepts", {}).get("municipality", {}).get("sources", [])
    covered: dict[str, str] = {}
    for source in sources:
        filename = str(source.get("file_name") or "")
        match = re.search(
            r"(?:^|[_-])([A-ZÀ-ÿ][A-Za-zÀ-ÿ .'-]{2,40})(?:[_-](?:AREA|APP|HIDRO|RESERVA|VEGETACAO|USO|SERVIDAO))",
            filename,
            re.IGNORECASE,
        )
        state = re.match(r"^([A-Z]{2})[_-]", filename)
        if match and state:
            covered[match.group(1).replace("_", " ").strip()] = state.group(1)
    if len(covered) != 1:
        raise HTTPException(
            status_code=409,
            detail="A cobertura atual não identifica um único município padrão. Informe uma localidade ou configure a cobertura nacional validada.",
        )
    return next(iter(covered.items()))


@router.get("/map")
def coverage_map(
    municipality: str | None = Query(default=None, min_length=2, max_length=80),
    uf: str | None = Query(default=None, min_length=2, max_length=2),
    offset: int = Query(default=0, ge=0, le=100000),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=1000),
) -> dict[str, Any]:
    """Retorna uma página do mapa para evitar respostas GeoJSON gigantes."""
    if offset >= MAX_FEATURES:
        raise HTTPException(status_code=416, detail="O limite operacional de geometrias do mapa foi atingido.")
    if municipality is None:
        municipality, inferred_uf = _infer_single_municipality()
        uf = uf or inferred_uf
    uf = (uf or resolve_municipality_uf(municipality)).upper()
    page = fetch_property_perimeters(
        municipality, uf=uf, limit=limit, offset=offset, timeout=12
    )
    features = page.get("features") or []
    matched = page.get("number_matched")
    has_more = bool(page.get("has_more"))
    if isinstance(matched, int):
        has_more = offset + len(features) < matched
    elif len(features) == limit:
        has_more = True
    truncated = offset + len(features) >= MAX_FEATURES and has_more
    return {
        "type": "FeatureCollection",
        "features": features,
        "coverage": {
            "municipality": municipality,
            "uf": uf,
            "scope": "municipality",
            "source": page.get("source"),
            "matched_count": matched,
            "returned_count": len(features),
            "offset": offset,
            "has_more": has_more and not truncated,
            "complete": matched is not None and not has_more,
            "truncated": truncated,
            "limit": MAX_FEATURES,
        },
        "notice": (
            "Mapa inicial com perímetros CAR declarados disponíveis na fonte consultada. "
            "A contagem da fonte e a quantidade de geometrias carregadas são informadas separadamente. "
            "CAR não comprova propriedade, posse ou regularidade ambiental."
        ),
    }
