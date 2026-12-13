"""Smoke test externo do serviço público ArcGIS/IBAMA para perímetros CAR de Campinas."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.sicar_arcgis import fetch_property_perimeters


def main() -> None:
    result = fetch_property_perimeters("Campinas", uf="SP", limit=2, offset=0, timeout=25)
    features = result["features"]
    if not features:
        raise SystemExit("ArcGIS respondeu, mas não retornou perímetros CAR para Campinas.")
    first = features[0]
    properties = first["properties"]
    if not properties.get("cod_imovel") or not first.get("geometry"):
        raise SystemExit("Amostra ArcGIS sem código CAR ou geometria.")
    print(json.dumps({
        "ok": True,
        "source": result["source"],
        "layer": result["layer"],
        "crs": result["crs"],
        "returned": len(features),
        "sample_property_code_present": bool(properties.get("cod_imovel")),
        "geometry_type": first["geometry"].get("type"),
        "municipality": properties.get("municipio"),
        "status": properties.get("status_imovel"),
        "declared_area_ha": properties.get("declared_area_ha"),
        "loaded_at": properties.get("loaded_at"),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
