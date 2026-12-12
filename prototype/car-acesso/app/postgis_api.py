"""Rotas aditivas para validar a persistência PostGIS sem alterar o MVP DuckDB."""
from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.postgis import connect, query_features

router = APIRouter(prefix="/api/v1/postgis", tags=["PostGIS"])
MAX_PAGE_SIZE = 500


class PostGISQueryRequest(BaseModel):
    dataset_id: str = Field(min_length=1, max_length=160)
    filters: dict[str, Any] = Field(default_factory=dict)
    fields: list[str] | None = None
    limit: int = Field(default=100, ge=1, le=MAX_PAGE_SIZE)
    offset: int = Field(default=0, ge=0)
    # BBox recebido pelo mapa em longitude/latitude (EPSG:4326).
    bbox: tuple[float, float, float, float] | None = None


def _metadata(dataset_id: str) -> dict[str, Any]:
    if not os.getenv("CAR_ACESSO_POSTGRES_DSN"):
        raise HTTPException(status_code=503, detail="Backend PostGIS não configurado.")
    try:
        with connect() as conn:
            row = conn.execute(
                "SELECT metadata FROM car_datasets WHERE dataset_id = %s",
                (dataset_id,),
            ).fetchone()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Banco PostGIS indisponível ou ainda não inicializado.") from exc
    if not row:
        raise HTTPException(status_code=404, detail="Conjunto não encontrado no PostGIS.")
    return row[0]


@router.get("/health")
def postgis_health() -> dict[str, Any]:
    if not os.getenv("CAR_ACESSO_POSTGRES_DSN"):
        raise HTTPException(status_code=503, detail="Backend PostGIS não configurado.")
    try:
        with connect() as conn:
            version = conn.execute("SELECT PostGIS_Version()").fetchone()[0]
        return {"status": "ok", "backend": "postgis", "postgis_version": version}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Banco PostGIS indisponível ou extensão não inicializada.") from exc


@router.get("/catalog")
def postgis_catalog() -> dict[str, Any]:
    if not os.getenv("CAR_ACESSO_POSTGRES_DSN"):
        raise HTTPException(status_code=503, detail="Backend PostGIS não configurado.")
    try:
        with connect() as conn:
            rows = conn.execute(
                "SELECT metadata FROM car_datasets ORDER BY imported_at DESC, dataset_id"
            ).fetchall()
        datasets = [row[0] for row in rows]
        return {"datasets": datasets, "message": None if datasets else "Nenhum conjunto foi migrado para PostGIS."}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Não foi possível consultar o catálogo PostGIS.") from exc


@router.post("/query")
def postgis_query(request: PostGISQueryRequest) -> dict[str, Any]:
    metadata = _metadata(request.dataset_id)
    columns = metadata.get("columns") or []
    available = {item.get("name") for item in columns if isinstance(item, dict)}
    fields = request.fields or [
        item["name"] for item in columns
        if isinstance(item, dict)
        and item.get("name") != metadata.get("geometry_column")
        and not item.get("name", "").startswith("__bbox_")
        and item.get("type") != "BLOB"
    ]
    if not fields:
        raise HTTPException(status_code=422, detail="Informe ao menos um campo.")
    unknown = set(fields) - available
    if unknown:
        raise HTTPException(status_code=422, detail=f"Campos não disponíveis: {', '.join(sorted(unknown))}")
    if request.bbox is not None:
        min_x, min_y, max_x, max_y = request.bbox
        if min_x >= max_x or min_y >= max_y:
            raise HTTPException(status_code=422, detail="A caixa espacial deve ter min_x < max_x e min_y < max_y.")
    try:
        result = query_features(
            request.dataset_id, filters=request.filters, bbox=request.bbox,
            srid=4326 if request.bbox is not None else None,
            limit=request.limit, offset=request.offset,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Falha ao consultar o conjunto no PostGIS.") from exc
    for record in result["records"]:
        record["properties"] = {
            key: value for key, value in record["properties"].items() if key in fields
        }
    return {
        "dataset": metadata, "filters": request.filters, "fields": fields,
        "total": result["total"], "limit": result["limit"], "offset": result["offset"],
        "records": result["records"],
        "notice": "Dados declaratórios não equivalem à validação oficial de regularidade ambiental.",
    }
