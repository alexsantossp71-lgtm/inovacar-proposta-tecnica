from __future__ import annotations

import base64
import csv
import io
from contextlib import asynccontextmanager
import os
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from shapely import from_wkb
from shapely.geometry import box, mapping
from shapely.ops import transform as transform_geometry
from pyproj import Transformer

from app.db import connect, get_metadata, initialize, list_metadata, table_exists
from app.postgis_api import (
    PostGISQueryRequest,
    postgis_catalog,
    postgis_export_csv,
    postgis_export_csv_get,
    postgis_geojson,
    postgis_health,
    postgis_query,
    postgis_related,
    resolve_dataset_id,
    router as postgis_router,
)
from app.postgis import dsn_configured, ensure_schema_if_missing
from app.semantic_api import router as semantic_router
from app.search_intent_api import router as search_intent_router
from app.groq_api import router as groq_router
from app.coverage_api import router as coverage_router
from app.ibge_districts_api import router as ibge_districts_router
from app.mapbiomas_api import router as mapbiomas_router
from app.territory_api import router as territory_router

MAX_PAGE_SIZE = int(os.getenv("CAR_ACESSO_MAX_PAGE_SIZE", "500"))
MAX_EXPORT_ROWS = int(os.getenv("CAR_ACESSO_MAX_EXPORT_ROWS", "50000"))
MAX_SPATIAL_CANDIDATES = int(os.getenv("CAR_ACESSO_MAX_SPATIAL_CANDIDATES", "100000"))


def _uses_postgis() -> bool:
    default_backend = "postgis" if os.getenv("VERCEL") == "1" else "duckdb"
    return os.getenv("CAR_ACESSO_BACKEND", default_backend).lower() == "postgis"


IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Vercel tem filesystem efemero; DuckDB local nao e persistente.
    if not _uses_postgis():
        initialize()
    elif dsn_configured():
        # Verifica tabelas de modo leve para evitar bloqueio por DDL em cold start.
        ensure_schema_if_missing()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="CAR Acesso API",
    version="0.3.0",
    description="Aplicativo local de consulta seletiva a conjuntos autorizados do CAR. Não substitui sistemas oficiais.",
)
allowed_origins = [item.strip() for item in os.getenv("CAR_ACESSO_ALLOWED_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000").split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.include_router(postgis_router)
app.include_router(semantic_router)
app.include_router(search_intent_router)
app.include_router(groq_router)
app.include_router(coverage_router)
app.include_router(ibge_districts_router)
app.include_router(mapbiomas_router)
app.include_router(territory_router)


class QueryRequest(BaseModel):
    dataset_id: str | None = None
    filters: dict[str, Any] = Field(default_factory=dict)
    fields: list[str] | None = None
    limit: int = Field(default=100, ge=1, le=MAX_PAGE_SIZE)
    offset: int = Field(default=0, ge=0)
    bbox: tuple[float, float, float, float] | None = None


def _quote_identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise HTTPException(status_code=422, detail=f"Nome de campo inválido: {value}")
    return '"' + value.replace('"', '""') + '"'


def _selected_dataset(dataset_id: str | None):
    metadata = get_metadata(dataset_id)
    if not metadata or not table_exists(metadata["table_name"]):
        raise HTTPException(status_code=409, detail="Conjunto de dados não encontrado ou ainda não importado.")
    return metadata, _quote_identifier(metadata["table_name"])


def _schema(table_name: str) -> list[dict[str, str]]:
    with connect() as con:
        rows = con.execute(f"DESCRIBE {_quote_identifier(table_name)}").fetchall()
    return [{"name": row[0], "type": row[1]} for row in rows]


def _default_fields(metadata: dict[str, Any], schema: list[dict[str, str]]) -> list[str]:
    geometry_column = metadata.get("geometry_column")
    return [
        column["name"] for column in schema
        if column["type"] != "BLOB"
        and column["name"] != geometry_column
        and not column["name"].startswith("__bbox_")
    ]

def _gpkg_wkb(value: Any) -> bytes | None:
    if not isinstance(value, (bytes, bytearray, memoryview)):
        return None
    blob = bytes(value)
    if len(blob) < 8 or blob[:2] != b"GP":
        return None
    envelope_code = (blob[3] >> 1) & 0x07
    envelope_sizes = {0: 0, 1: 4, 2: 6, 3: 6, 4: 8}
    if envelope_code not in envelope_sizes:
        return None
    offset = 8 + envelope_sizes[envelope_code] * 8
    return blob[offset:] if len(blob) > offset else None


def _intersects_bbox(value: Any, bbox: tuple[float, float, float, float]) -> bool:
    wkb = _gpkg_wkb(value)
    if not wkb:
        return False
    try:
        geometry = from_wkb(wkb)
        return not geometry.is_empty and geometry.intersects(box(*bbox))
    except Exception:
        return False

def _json_value(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray, memoryview)):
        return base64.b64encode(bytes(value)).decode("ascii")
    return value


def _stream_csv(sql: str, params: list[Any]):
    def generate():
        with connect() as con:
            cursor = con.execute(sql, params)
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow([column[0] for column in cursor.description])
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)
            while batch := cursor.fetchmany(2000):
                writer.writerows(batch)
                yield output.getvalue()
                output.seek(0)
                output.truncate(0)
    return generate()


def _stream_spatial_csv(sql: str, params: list[Any], bbox: tuple[float, float, float, float]):
    def generate():
        with connect() as con:
            cursor = con.execute(sql, params)
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow([column[0] for column in cursor.description[:-1]])
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)
            while batch := cursor.fetchmany(1000):
                for row in batch:
                    if _intersects_bbox(row[-1], bbox):
                        writer.writerow(row[:-1])
                if output.tell():
                    yield output.getvalue()
                    output.seek(0)
                    output.truncate(0)
    return generate()


def _build_where(filters: dict[str, Any], columns: set[str], bbox: tuple[float, float, float, float] | None = None) -> tuple[str, list[Any]]:
    if len(filters) > 20:
        raise HTTPException(status_code=422, detail="O limite é de 20 filtros por consulta.")
    clauses: list[str] = []
    params: list[Any] = []
    for field, value in filters.items():
        if isinstance(value, list) and len(value) > 100:
            raise HTTPException(status_code=422, detail=f"O filtro {field} excede 100 valores.")
        if field not in columns:
            raise HTTPException(status_code=422, detail=f"Campo não disponível no conjunto: {field}")
        identifier = _quote_identifier(field)
        if isinstance(value, list):
            if not value:
                clauses.append("FALSE")
            else:
                placeholders = ", ".join(["?"] * len(value))
                clauses.append(f"CAST({identifier} AS VARCHAR) IN ({placeholders})")
                params.extend(str(item) for item in value)
        elif value is None:
            clauses.append(f"{identifier} IS NULL")
        else:
            clauses.append(f"CAST({identifier} AS VARCHAR) = ?")
            params.append(str(value))
    if bbox is not None:
        min_x, min_y, max_x, max_y = bbox
        if min_x >= max_x or min_y >= max_y:
            raise HTTPException(status_code=422, detail="A caixa espacial deve ter min_x < max_x e min_y < max_y.")
        bbox_fields = {"__bbox_min_x", "__bbox_min_y", "__bbox_max_x", "__bbox_max_y"}
        if not bbox_fields.issubset(columns):
            raise HTTPException(status_code=422, detail="O conjunto não possui envelope espacial GeoPackage para consulta por caixa delimitadora.")
        clauses.extend([
            '"__bbox_max_x" >= ?', '"__bbox_min_x" <= ?',
            '"__bbox_max_y" >= ?', '"__bbox_min_y" <= ?',
        ])
        params.extend([min_x, max_x, min_y, max_y])
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), params


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    page = Path(__file__).parent / "static" / "index.html"
    return page.read_text(encoding="utf-8")


@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    if _uses_postgis():
        payload = postgis_health()
        return {"service": "car-acesso-api", **payload}
    return {
        "status": "ok",
        "service": "car-acesso-api",
        "backend": "duckdb",
        "version": "0.3.0",
        "datasets": len(list_metadata()),
    }


@app.get("/api/v1/catalog")
def catalog() -> dict[str, Any]:
    if _uses_postgis():
        return postgis_catalog()
    datasets = list_metadata()
    return {"datasets": datasets, "message": None if datasets else "Nenhum conjunto foi importado."}


@app.get("/api/v1/related/{cod_imovel}")
def related_records(cod_imovel: str) -> dict[str, Any]:
    """Busca o mesmo código de imóvel em todos os conjuntos importados."""
    if _uses_postgis():
        return postgis_related(cod_imovel)
    matches = []
    for metadata in list_metadata():
        table_name = metadata["table_name"]
        schema = _schema(table_name)
        available = {column["name"] for column in schema}
        if "cod_imovel" not in available:
            continue
        fields = _default_fields(metadata, schema)
        table = _quote_identifier(table_name)
        selected = ", ".join(_quote_identifier(field) for field in fields)
        with connect() as con:
            rows = con.execute(
                f"SELECT {selected} FROM {table} WHERE CAST(cod_imovel AS VARCHAR) = ? LIMIT 100",
                [cod_imovel],
            ).fetchall()
            names = [item[0] for item in con.description]
        if rows:
            matches.append({
                "dataset": metadata,
                "records": [{name: _json_value(value) for name, value in zip(names, row)} for row in rows],
            })
    return {"cod_imovel": cod_imovel, "datasets_found": len(matches), "matches": matches}


def _to_postgis_request(request: QueryRequest, *, require_geometry: bool = False) -> PostGISQueryRequest:
    metadata = resolve_dataset_id(request.dataset_id, require_geometry=require_geometry)
    return PostGISQueryRequest(
        dataset_id=str(metadata["dataset_id"]),
        filters=request.filters,
        fields=request.fields,
        limit=request.limit,
        offset=request.offset,
        bbox=request.bbox,
    )


@app.post("/api/v1/query")
def query_records(request: QueryRequest) -> dict[str, Any]:
    if _uses_postgis():
        return postgis_query(_to_postgis_request(request))
    metadata, table = _selected_dataset(request.dataset_id)
    available = {column["name"] for column in _schema(metadata["table_name"])}
    schema = _schema(metadata["table_name"])
    fields = request.fields or _default_fields(metadata, schema)
    if not fields:
        raise HTTPException(status_code=422, detail="Informe ao menos um campo.")
    unknown = set(fields) - available
    if unknown:
        raise HTTPException(status_code=422, detail=f"Campos não disponíveis: {', '.join(sorted(unknown))}")
    where, params = _build_where(request.filters, available, request.bbox)
    selected = ", ".join(_quote_identifier(field) for field in fields)
    geometry_column = metadata.get("geometry_column")
    if request.bbox is not None and geometry_column:
        geometry_identifier = _quote_identifier(geometry_column)
        with connect() as con:
            candidate_count = con.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
            if candidate_count > MAX_SPATIAL_CANDIDATES:
                raise HTTPException(status_code=413, detail=f"Recorte muito amplo: {candidate_count} candidatos. Reduza a caixa espacial (limite {MAX_SPATIAL_CANDIDATES}).")
            candidates = con.execute(
                f"SELECT {selected}, {geometry_identifier} FROM {table}{where}", params
            ).fetchall()
        exact_rows = [row for row in candidates if _intersects_bbox(row[-1], request.bbox)]
        total = len(exact_rows)
        page = exact_rows[request.offset:request.offset + request.limit]
        rows = [row[:-1] for row in page]
        names = fields
    else:
        with connect() as con:
            total = con.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
            rows = con.execute(
                f"SELECT {selected} FROM {table}{where} LIMIT ? OFFSET ?",
                [*params, request.limit, request.offset],
            ).fetchall()
            names = [item[0] for item in con.description]
    return {
        "dataset": metadata, "filters": request.filters, "fields": fields,
        "total": total, "limit": request.limit, "offset": request.offset,
        "records": [{name: _json_value(value) for name, value in zip(names, row)} for row in rows],
        "notice": "Dados declaratórios não equivalem à validação oficial de regularidade ambiental.",
    }


@app.post("/api/v1/geojson")
def query_geojson(request: QueryRequest) -> dict[str, Any]:
    if _uses_postgis():
        return postgis_geojson(_to_postgis_request(request, require_geometry=True))
    metadata, table = _selected_dataset(request.dataset_id)
    geometry_column = metadata.get("geometry_column")
    if not geometry_column:
        raise HTTPException(status_code=422, detail="O conjunto selecionado não possui geometria GeoPackage.")
    if metadata.get("srs_id") is None:
        raise HTTPException(status_code=422, detail="O GeoPackage não informa SRID; não é seguro posicionar essas feições no mapa.")
    schema = _schema(metadata["table_name"])
    available = {column["name"] for column in schema}
    properties = request.fields or _default_fields(metadata, schema)
    if set(properties) - available:
        raise HTTPException(status_code=422, detail="Um ou mais campos solicitados não existem no conjunto.")
    if geometry_column in properties:
        properties = [field for field in properties if field != geometry_column]
    where, params = _build_where(request.filters, available, request.bbox)
    selected = ", ".join(_quote_identifier(field) for field in properties)
    geom = _quote_identifier(geometry_column)
    with connect() as con:
        if request.bbox is not None:
            candidate_count = con.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
            if candidate_count > MAX_SPATIAL_CANDIDATES:
                raise HTTPException(status_code=413, detail=f"Recorte muito amplo: {candidate_count} candidatos. Reduza a caixa espacial (limite {MAX_SPATIAL_CANDIDATES}).")
            rows = con.execute(f"SELECT {selected}, {geom} FROM {table}{where}", params).fetchall()
        else:
            rows = con.execute(f"SELECT {selected}, {geom} FROM {table}{where} LIMIT ? OFFSET ?", [*params, request.limit, request.offset]).fetchall()
    features = []
    rectangle = box(*request.bbox) if request.bbox else None
    transformer = None
    if metadata.get("srs_id") and int(metadata["srs_id"]) != 4326:
        try:
            transformer = Transformer.from_crs(int(metadata["srs_id"]), 4326, always_xy=True)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"SRID não suportado para o mapa: {metadata['srs_id']}") from exc
    for row in rows:
        try:
            wkb = _gpkg_wkb(row[-1])
            if not wkb:
                continue
            geometry = from_wkb(wkb)
            if geometry.is_empty or (rectangle is not None and not geometry.intersects(rectangle)):
                continue
            if transformer is not None:
                geometry = transform_geometry(transformer.transform, geometry)
            features.append({"type": "Feature", "geometry": mapping(geometry),
                "properties": {name: _json_value(value) for name, value in zip(properties, row[:-1])}})
        except Exception:
            continue
    total = len(features) if request.bbox is not None else len(features) + request.offset
    if request.bbox is not None:
        features = features[request.offset:request.offset + request.limit]
    return {"type": "FeatureCollection", "dataset": metadata, "total": total,
        "features": features, "notice": "Geometrias derivadas dos arquivos importados; não constituem validação oficial."}

@app.post("/api/v1/export.csv")
def export_csv_post(request: QueryRequest) -> StreamingResponse:
    if _uses_postgis():
        return postgis_export_csv(_to_postgis_request(request))
    metadata, table = _selected_dataset(request.dataset_id)
    available = {column["name"] for column in _schema(metadata["table_name"])}
    schema = _schema(metadata["table_name"])
    fields = request.fields or _default_fields(metadata, schema)
    if not fields:
        raise HTTPException(status_code=422, detail="Informe ao menos um campo para exportar.")
    unknown = set(fields) - available
    if unknown:
        raise HTTPException(status_code=422, detail=f"Campos não disponíveis: {', '.join(sorted(unknown))}")
    binary_fields = {column["name"] for column in schema if column["type"] == "BLOB"}
    if metadata.get("geometry_column"):
        binary_fields.add(metadata["geometry_column"])
    if set(fields) & binary_fields:
        raise HTTPException(status_code=422, detail="Colunas binárias de geometria não podem ser exportadas diretamente para CSV.")
    where, params = _build_where(request.filters, available, request.bbox)
    selected = ", ".join(_quote_identifier(field) for field in fields)
    geometry_column = metadata.get("geometry_column")
    spatial_export = request.bbox is not None and geometry_column is not None
    if spatial_export:
        geometry_identifier = _quote_identifier(geometry_column)
        with connect() as con:
            candidate_count = con.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
        if candidate_count > MAX_EXPORT_ROWS:
            raise HTTPException(status_code=413, detail=f"Recorte com {candidate_count} candidatos excede o limite de exportação {MAX_EXPORT_ROWS}. Reduza a caixa.")
        stream = _stream_spatial_csv(f"SELECT {selected}, {geometry_identifier} FROM {table}{where}", params, request.bbox)
    else:
        with connect() as con:
            total = con.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
        if total > MAX_EXPORT_ROWS:
            raise HTTPException(status_code=413, detail=f"Resultado com {total} linhas excede o limite {MAX_EXPORT_ROWS}.")
        stream = _stream_csv(f"SELECT {selected} FROM {table}{where}", params)
    return StreamingResponse(
        stream,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="car-acesso-consulta.csv"'},
    )


@app.get("/api/v1/export.csv")
def export_csv(
    uf: str | None = Query(default=None),
    municipio: str | None = Query(default=None),
    situacao: str | None = Query(default=None),
    limit: int = Query(default=10000, ge=1, le=MAX_EXPORT_ROWS),
    dataset_id: str | None = Query(default=None),
) -> StreamingResponse:
    if _uses_postgis():
        return postgis_export_csv_get(
            uf=uf,
            municipio=municipio,
            situacao=situacao,
            limit=limit,
            dataset_id=dataset_id,
        )
    metadata, table = _selected_dataset(dataset_id)
    available = {column["name"] for column in _schema(metadata["table_name"])}
    filters = {key: value for key, value in {"uf": uf, "municipio": municipio, "situacao": situacao}.items() if value is not None}
    missing = set(filters) - available
    if missing:
        raise HTTPException(status_code=422, detail=f"Campos não encontrados: {', '.join(sorted(missing))}. Use POST /api/v1/export.csv com os nomes reais.")
    where, params = _build_where(filters, available)
    with connect() as con:
        total = con.execute(f"SELECT COUNT(*) FROM {table}{where}", params).fetchone()[0]
    if total > limit:
        raise HTTPException(status_code=413, detail=f"Resultado com {total} linhas excede o limite {limit}.")
    export_fields = _default_fields(metadata, _schema(metadata["table_name"]))
    selected = ", ".join(_quote_identifier(field) for field in export_fields)
    return StreamingResponse(
        _stream_csv(f"SELECT {selected} FROM {table}{where} LIMIT ?", [*params, limit]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="car-acesso-consulta.csv"'},
    )
