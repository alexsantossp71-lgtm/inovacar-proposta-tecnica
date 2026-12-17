from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/v1/mapbiomas", tags=["MapBiomas"])
_DATA_PATH = Path(__file__).parent / "data" / "mapbiomas_campinas_collection11.json"


def _load_data() -> dict[str, Any]:
    try:
        with _DATA_PATH.open(encoding="utf-8") as source:
            payload = json.load(source)
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail="Série municipal MapBiomas indisponível.") from exc
    if payload.get("ibge_code") != "3509502" or payload.get("collection") != "11":
        raise HTTPException(status_code=503, detail="Metadados da série municipal inválidos.")
    return payload


@router.get("/campinas")
def campinas_series(
    start_year: int = Query(default=1985, ge=1985, le=2025),
    end_year: int = Query(default=2025, ge=1985, le=2025),
) -> dict[str, Any]:
    """Série municipal agregada; não contém nem representa imóveis CAR individuais."""
    if start_year > end_year:
        raise HTTPException(status_code=422, detail="Ano inicial deve ser menor ou igual ao ano final.")
    payload = _load_data()
    years = payload["years"]
    indexes = [i for i, year in enumerate(years) if start_year <= year <= end_year]
    result = {
        **{key: value for key, value in payload.items() if key != "series"},
        "years": [years[i] for i in indexes],
        "series": {
            name: [values[i] for i in indexes]
            for name, values in payload["series"].items()
        },
        "scope": "municipal",
        "property_level": False,
        "ingestion_status": "published_in_application",
    }
    if indexes:
        result["change_ha"] = {
            name: round(values[indexes[-1]] - values[indexes[0]], 1)
            for name, values in payload["series"].items()
        }
    return result
