"""Rotas HTTP experimentais para consultas no PostgreSQL/PostGIS."""
from __future__ import annotations

import csv
import io
import os
from typing import Any, Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.postgis import connect, query_features

router = APIRouter(prefix="/api/v1/postgis", tags=["PostGIS"])
MAX_PAGE_SIZE = 500
MAX_EXPORT_ROWS = int(os.getenv("CAR_ACESSO_MAX_EXPORT_ROWS", "50000"))
RELATED_LIMIT = 100


class PostGISQueryRequest(BaseModel):
    dataset_id: str = Field(min_length=1, max_length=160)
    filters: dict[str, Any] = Field(default_factory=dict)
    fields: list[str] | None = None
    limit: int = Field(default=100, ge=1, le=MAX_PAGE_SIZE)
    offset: int = Field(default=0, ge=0)
    # BBox recebido pelo mapa em longitude/latitude (EPSG:4326).
    bbox: tuple[float, float, float, float] | None = None


def _require_database() -> None:
    if not os.getenv("CAR_ACESSO_POSTGRES_DSN"):
        raise HTTPException(status_code=503, detail="Backend PostGIS não configurado.")


def _metadata(dataset_id: str) -> dict[str, Any]:
    _require_database()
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


def _catalog() -> list[dict[str, Any]]:
    _require_database()
    try:
        with connect() as conn:
            rows = conn.execute(
                "SELECT metadata FROM car_datasets ORDER BY imported_at DESC, dataset_id"
            ).fetchall()
        return [row[0] for row in rows]
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Não foi possível consultar o catálogo PostGIS.") from exc


def _available_fields(metadata: dict[str, Any]) -> list[str]:
    return [
        item["name"] for item in (metadata.get("columns") or [])
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    ]


def _selected_fields(metadata: dict[str, Any], requested: list[str] | None) -> list[str]:
    columns = metadata.get("columns") or []
    available = set(_available_fields(metadata))
    if requested is None:
        fields = [
            item["name"] for item in columns
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and item.get("name") != metadata.get("geometry_column")
            and not item.get("name", "").startswith("__bbox_")
            and item.get("type") != "BLOB"
        ]
    else:
        fields = requested
    if not fields:
        raise HTTPException(status_code=422, detail="Informe ao menos um campo.")
    if len(fields) > 200 or len(fields) != len(set(fields)):
        raise HTTPException(status_code=422, detail="A seleção deve conter até 200 campos únicos.")
    unknown = set(fields) - available
    if unknown:
        raise HTTPException(status_code=422, detail=f"Campos não disponíveis: {', '.join(sorted(unknown))}")
    binary = {
        item["name"] for item in columns
        if isinstance(item, dict) and item.get("type") == "BLOB"
    }
    if set(fields) & binary:
        raise HTTPException(status_code=422, detail="Campos binários não podem ser exportados ou exibidos nesta rota.")
    return fields


def _validate_bbox(bbox: tuple[float, float, float, float] | None) -> None:
    if bbox is None:
        return
    min_x, min_y, max_x, max_y = bbox
    if min_x >= max_x or min_y >= max_y:
        raise HTTPException(status_code=422, detail="A caixa espacial deve ter min_x < max_x e min_y < max_y.")
    if min_x < -180 or max_x > 180 or min_y < -90 or max_y > 90:
        raise HTTPException(status_code=422, detail="A bbox deve estar em longitude/latitude EPSG:4326.")


def _run_query(request: PostGISQueryRequest, fields: list[str]) -> dict[str, Any]:
    _validate_bbox(request.bbox)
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
    return result


@router.get("/health")
def postgis_health() -> dict[str, Any]:
    _require_database()
    try:
        with connect() as conn:
            version = conn.execute("SELECT PostGIS_Version()").fetchone()[0]
        return {"status": "ok", "backend": "postgis", "postgis_version": version}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Banco PostGIS indisponível ou extensão não inicializada.") from exc


@router.get("/catalog")
def postgis_catalog() -> dict[str, Any]:
    datasets = _catalog()
    return {"datasets": datasets, "message": None if datasets else "Nenhum conjunto foi migrado para PostGIS."}


@router.post("/query")
def postgis_query(request: PostGISQueryRequest) -> dict[str, Any]:
    metadata = _metadata(request.dataset_id)
    fields = _selected_fields(metadata, request.fields)
    result = _run_query(request, fields)
    return {
        "dataset": metadata, "filters": request.filters, "fields": fields,
        "total": result["total"], "limit": result["limit"], "offset": result["offset"],
        "records": [record["properties"] for record in result["records"]],
        "notice": "Dados declaratórios não equivalem à validação oficial de regularidade ambiental.",
    }


@router.post("/geojson")
def postgis_geojson(request: PostGISQueryRequest) -> dict[str, Any]:
    metadata = _metadata(request.dataset_id)
    if not metadata.get("geometry_column"):
        raise HTTPException(status_code=422, detail="O conjunto selecionado não possui geometria.")
    fields = _selected_fields(metadata, request.fields)
    result = _run_query(request, fields)
    return {
        "type": "FeatureCollection",
        "dataset": metadata,
        "total": result["total"],
        "features": [
            {"type": "Feature", "geometry": record.get("geometry"), "properties": record.get("properties", {})}
            for record in result["records"] if record.get("geometry") is not None
        ],
    }


@router.get("/related/{cod_imovel}")
def postgis_related(cod_imovel: str) -> dict[str, Any]:
    """Localiza o mesmo código de imóvel nos conjuntos migrados para PostGIS."""
    if not cod_imovel or len(cod_imovel) > 256:
        raise HTTPException(status_code=422, detail="Código do imóvel inválido.")
    matches = []
    for metadata in _catalog():
        if "cod_imovel" not in _available_fields(metadata):
            continue
        dataset_id = str(metadata.get("dataset_id", ""))
        try:
            result = query_features(
                dataset_id, filters={"cod_imovel": cod_imovel},
                limit=RELATED_LIMIT, offset=0,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Falha ao pesquisar registros relacionados no PostGIS.") from exc
        if result["records"]:
            fields = _selected_fields(metadata, None)
            for record in result["records"]:
                record["properties"] = {
                    key: value for key, value in record["properties"].items() if key in fields
                }
            matches.append({
                "dataset": metadata,
                "total": result["total"],
                "records": [record["properties"] for record in result["records"]],
                "truncated": result["total"] > RELATED_LIMIT,
            })
    return {
        "cod_imovel": cod_imovel,
        "datasets_found": len(matches),
        "matches": matches,
        "notice": "Correspondência por código declaratório; não representa validação oficial do imóvel.",
    }


def _csv_stream(dataset_id: str, filters: dict[str, Any], fields: list[str],
                bbox: tuple[float, float, float, float] | None, total: int) -> Iterator[str]:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(fields)
    yield output.getvalue()
    output.seek(0)
    output.truncate(0)
    offset = 0
    while offset < total:
        page_limit = min(MAX_PAGE_SIZE, total - offset)
        try:
            page = query_features(
                dataset_id, filters=filters, bbox=bbox,
                srid=4326 if bbox is not None else None,
                limit=page_limit, offset=offset,
            )
        except Exception:
            # Erros ocorridos após o início do streaming não podem ser convertidos
            # em HTTP; o servidor encerra a resposta sem produzir CSV parcial válido.
            raise
        records = page["records"]
        if not records:
            break
        for record in records:
            properties = record["properties"]
            writer.writerow([properties.get(field) for field in fields])
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)
        offset += len(records)


@router.post("/export.csv")
def postgis_export_csv(request: PostGISQueryRequest) -> StreamingResponse:
    metadata = _metadata(request.dataset_id)
    fields = _selected_fields(metadata, request.fields)
    _validate_bbox(request.bbox)
    try:
        count = query_features(
            request.dataset_id, filters=request.filters, bbox=request.bbox,
            srid=4326 if request.bbox is not None else None,
            limit=1, offset=0,
        )["total"]
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Falha ao contar registros para exportação PostGIS.") from exc
    if count > MAX_EXPORT_ROWS:
        raise HTTPException(
            status_code=413,
            detail=f"Resultado com {count} linhas excede o limite de exportação {MAX_EXPORT_ROWS}. Reduza os filtros ou a bbox.",
        )
    stream = _csv_stream(request.dataset_id, request.filters, fields, request.bbox, count)
    return StreamingResponse(
        stream,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="car-acesso-postgis.csv"'},
    )
