"""Mapa inicial e escopo geográfico inferido pela cobertura local disponível."""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.search_intent_api import _catalog
from app.sicar_arcgis import fetch_property_perimeters, resolve_municipality_uf

router = APIRouter(prefix="/api/v1/coverage", tags=["Cobertura territorial"])

PAGE_SIZE = 1000
MAX_FEATURES = 10000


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
) -> dict[str, Any]:
    """Carrega os perímetros da única cobertura local ou do município informado."""
    if municipality is None:
        municipality, inferred_uf = _infer_single_municipality()
        uf = uf or inferred_uf
    uf = (uf or resolve_municipality_uf(municipality)).upper()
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
        offset += PAGE_SIZE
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
