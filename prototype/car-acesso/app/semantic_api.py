"""Endpoints do catálogo semântico da pesquisa orientada por intenção."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.postgis import connect, dsn_configured
from app.semantic_catalog import build_semantic_catalog

router = APIRouter(prefix="/api/v1/semantic", tags=["Catálogo semântico"])


@router.get("/catalog")
def semantic_catalog() -> dict:
    if not dsn_configured():
        raise HTTPException(
            status_code=503,
            detail="Catálogo semântico requer o backend PostgreSQL/PostGIS configurado.",
        )
    try:
        with connect() as conn:
            rows = conn.execute(
                "SELECT metadata FROM car_datasets ORDER BY dataset_id"
            ).fetchall()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os metadados do catálogo PostGIS.",
        ) from exc
    datasets = [row[0] for row in rows]
    return build_semantic_catalog(datasets)
