"""Mapa inicial e escopo geográfico inferido pela cobertura local disponível."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.search_intent_api import _catalog
from app.sicar_arcgis import fetch_property_perimeters, resolve_municipality_uf
from app.source_orchestration import validated_coverage_metadata

router = APIRouter(prefix="/api/v1/coverage", tags=["Cobertura territorial"])

MAX_FEATURES = 10000
DEFAULT_PAGE_SIZE = 500


def _infer_single_municipality() -> tuple[str, str]:
    catalog = _catalog()
    if not catalog.get("available"):
        raise HTTPException(status_code=503, detail="Catálogo territorial indisponível; não é seguro inferir a abrangência do mapa.")
    sources = catalog.get("concepts", {}).get("municipality", {}).get("sources", [])
    covered: dict[tuple[str, str, str], tuple[str, str]] = {}
    for source in sources:
        metadata = validated_coverage_metadata(source.get("coverage_metadata"))
        if not metadata:
            continue
        key = (metadata["municipality"].casefold(), metadata["uf"], metadata["ibge_municipality_code"])
        covered[key] = (metadata["municipality"], metadata["uf"])
    if len(covered) != 1:
        raise HTTPException(
            status_code=409,
            detail="Não há cobertura municipal única com metadados explícitos, limite oficial identificado e completude validada. Informe o município ou registre a evidência territorial do conjunto.",
        )
    return next(iter(covered.values()))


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
    try:
        page = fetch_property_perimeters(
            municipality, uf=uf, limit=limit, offset=offset, timeout=12
        )
    except Exception as exc:
        # A fonte ArcGIS é externa e pode expirar o prazo ou ficar indisponível.
        # Isso é indisponibilidade temporária, não falha interna da aplicação.
        raise HTTPException(
            status_code=503,
            detail="A fonte pública de perímetros CAR está temporariamente indisponível. Tente novamente em instantes.",
        ) from exc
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
            # Tamanho da página desta resposta, distinto do teto acumulado do mapa.
            "page_size": limit,
            "max_features": MAX_FEATURES,
            "truncated": truncated,
        },
        "notice": (
            "Mapa inicial com perímetros CAR declarados disponíveis na fonte consultada. "
            "A contagem da fonte e a quantidade de geometrias carregadas são informadas separadamente. "
            "CAR não comprova propriedade, posse ou regularidade ambiental."
        ),
    }
