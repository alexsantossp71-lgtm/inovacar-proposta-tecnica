from __future__ import annotations

import csv
import io
from contextlib import asynccontextmanager
import os
import re
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from pathlib import Path
from pydantic import BaseModel, Field

from app.db import connect, get_metadata, initialize, table_exists

MAX_PAGE_SIZE = int(os.getenv("CAR_ACESSO_MAX_PAGE_SIZE", "500"))
MAX_EXPORT_ROWS = int(os.getenv("CAR_ACESSO_MAX_EXPORT_ROWS", "50000"))
IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="CAR Acesso API",
    version="0.1.0",
    description=(
        "MVP para consulta seletiva a conjuntos autorizados do CAR/SICAR. "
        "A API não substitui sistemas oficiais nem certifica a regularidade ambiental."
    ),
)


class QueryRequest(BaseModel):
    filters: dict[str, Any] = Field(default_factory=dict)
    fields: list[str] | None = None
    limit: int = Field(default=100, ge=1, le=MAX_PAGE_SIZE)
    offset: int = Field(default=0, ge=0)


def _quote_identifier(value: str) -> str:
    if not IDENTIFIER.fullmatch(value):
        raise HTTPException(status_code=422, detail=f"Nome de campo inválido: {value}")
    return '"' + value.replace('"', '""') + '"'


def _stream_csv(sql: str, params: list[Any]):
    """Gera CSV em lotes, mantendo a conexão aberta durante a transmissão."""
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


def _schema() -> list[dict[str, str]]:
    if not table_exists():
        return []
    with connect() as con:
        rows = con.execute("DESCRIBE car_records").fetchall()
    return [{"name": row[0], "type": row[1]} for row in rows]


def _build_where(filters: dict[str, Any], columns: set[str]) -> tuple[str, list[Any]]:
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
    return (" WHERE " + " AND ".join(clauses) if clauses else ""), params


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    page = Path(__file__).parent / "static" / "index.html"
    return page.read_text(encoding="utf-8")


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "car-acesso-api", "version": "0.1.0"}


@app.get("/api/v1/catalog")
def catalog() -> dict[str, Any]:
    metadata = get_metadata()
    return {
        "datasets": [metadata] if metadata else [],
        "message": None if metadata else "Nenhum conjunto foi importado. Consulte o guia de ingestão.",
    }


@app.post("/api/v1/query")
def query_records(request: QueryRequest) -> dict[str, Any]:
    metadata = get_metadata()
    if not metadata or not table_exists():
        raise HTTPException(status_code=409, detail="Nenhum conjunto de dados foi importado.")
    schema = _schema()
    available = {column["name"] for column in schema}
    fields = request.fields or list(available)
    if not fields:
        raise HTTPException(status_code=422, detail="Informe ao menos um campo.")
    unknown = set(fields) - available
    if unknown:
        raise HTTPException(status_code=422, detail=f"Campos não disponíveis: {', '.join(sorted(unknown))}")
    where, params = _build_where(request.filters, available)
    selected = ", ".join(_quote_identifier(field) for field in fields)
    with connect() as con:
        total = con.execute(f"SELECT COUNT(*) FROM car_records{where}", params).fetchone()[0]
        rows = con.execute(
            f"SELECT {selected} FROM car_records{where} LIMIT ? OFFSET ?",
            [*params, request.limit, request.offset],
        ).fetchall()
        names = [item[0] for item in con.description]
    records = [dict(zip(names, row)) for row in rows]
    return {
        "dataset": metadata,
        "filters": request.filters,
        "fields": fields,
        "total": total,
        "limit": request.limit,
        "offset": request.offset,
        "records": records,
        "notice": "Dados declaratórios ou derivados não equivalem a validação oficial de regularidade ambiental.",
    }


@app.post("/api/v1/export.csv")
def export_csv_post(request: QueryRequest) -> StreamingResponse:
    metadata = get_metadata()
    if not metadata or not table_exists():
        raise HTTPException(status_code=409, detail="Nenhum conjunto de dados foi importado.")
    available = {column["name"] for column in _schema()}
    fields = request.fields or list(available)
    if not fields:
        raise HTTPException(status_code=422, detail="Informe ao menos um campo para exportar.")
    unknown = set(fields) - available
    if unknown:
        raise HTTPException(status_code=422, detail=f"Campos não disponíveis: {', '.join(sorted(unknown))}")
    where, params = _build_where(request.filters, available)
    selected = ", ".join(_quote_identifier(field) for field in fields)
    with connect() as con:
        total = con.execute(f"SELECT COUNT(*) FROM car_records{where}", params).fetchone()[0]
    if total > MAX_EXPORT_ROWS:
        raise HTTPException(status_code=413, detail=f"Resultado com {total} linhas excede o limite {MAX_EXPORT_ROWS}. Refine os filtros.")
    return StreamingResponse(
        _stream_csv(f"SELECT {selected} FROM car_records{where}", params),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="car-acesso-consulta.csv"'},
    )


@app.get("/api/v1/export.csv")
def export_csv(
    uf: str | None = Query(default=None, description="Filtro exato por UF, se houver esse campo"),
    municipio: str | None = Query(default=None, description="Filtro exato por município, se houver esse campo"),
    situacao: str | None = Query(default=None, description="Filtro exato por situação, se houver esse campo"),
    limit: int = Query(default=10000, ge=1, le=MAX_EXPORT_ROWS),
) -> StreamingResponse:
    metadata = get_metadata()
    if not metadata or not table_exists():
        raise HTTPException(status_code=409, detail="Nenhum conjunto de dados foi importado.")
    available = {column["name"] for column in _schema()}
    candidates = {"uf": uf, "municipio": municipio, "situacao": situacao}
    filters = {key: value for key, value in candidates.items() if value is not None}
    missing = set(filters) - available
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"O conjunto importado não contém os campos esperados: {', '.join(sorted(missing))}. Use POST /api/v1/query com os nomes reais dos campos.",
        )
    where, params = _build_where(filters, available)
    with connect() as con:
        total = con.execute(f"SELECT COUNT(*) FROM car_records{where}", params).fetchone()[0]
    if total > limit:
        raise HTTPException(status_code=413, detail=f"Resultado com {total} linhas excede o limite {limit}. Refine os filtros.")
    return StreamingResponse(
        _stream_csv(f"SELECT * FROM car_records{where} LIMIT ?", [*params, limit]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="car-acesso-consulta.csv"'},
    )
