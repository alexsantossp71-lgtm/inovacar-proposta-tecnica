"""Opt-in live smoke test for the public SICAR/SP WFS (TLS verification stays enabled)."""
from __future__ import annotations

import json
import ssl
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

BASE = "https://geoserver.car.gov.br/geoserver/sicar/ows"
TLS_CONTEXT = ssl.create_default_context()
TLS_CONTEXT.maximum_version = ssl.TLSVersion.TLSv1_2
LAYER = "sicar:sicar_imoveis_sp"
HEADERS = {"User-Agent": "InovaCAR-live-smoke/0.1", "Accept": "application/json, application/xml"}


def get(params: dict[str, str], accept: str) -> bytes:
    request = Request(BASE + "?" + urlencode(params), headers={**HEADERS, "Accept": accept})
    with urlopen(request, timeout=30, context=TLS_CONTEXT) as response:
        if response.status != 200:
            raise RuntimeError(f"SICAR WFS respondeu HTTP {response.status}")
        return response.read()


def main() -> None:
    capabilities = get(
        {"service": "WFS", "version": "2.0.0", "request": "GetCapabilities"},
        "application/xml",
    )
    root = ET.fromstring(capabilities)
    advertised = {element.text for element in root.iter() if element.tag.endswith("Name") and element.text}
    if LAYER not in advertised:
        raise RuntimeError(f"Camada {LAYER} não anunciada pelo serviço WFS")

    payload = json.loads(get(
        {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": LAYER,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "count": "1",
            "startIndex": "0",
            "CQL_FILTER": "municipio ILIKE 'Campinas'",
        },
        "application/json",
    ).decode("utf-8"))
    if payload.get("type") != "FeatureCollection":
        raise RuntimeError("WFS não retornou GeoJSON FeatureCollection")
    features = payload.get("features") or []
    if not features:
        raise RuntimeError("WFS não retornou nenhum imóvel para Campinas/SP")
    feature = features[0]
    props = feature.get("properties") or {}
    if not props.get("cod_imovel") or not feature.get("geometry"):
        raise RuntimeError("Feição WFS sem código CAR ou geometria")
    print(json.dumps({
        "ok": True,
        "layer": LAYER,
        "numberMatched": payload.get("numberMatched", payload.get("totalFeatures")),
        "numberReturned": len(features),
        "sample_cod_imovel": props.get("cod_imovel"),
        "sample_municipio": props.get("municipio"),
        "sample_area_ha": props.get("area"),
        "sample_status": props.get("status_imovel"),
        "geometry_type": feature["geometry"].get("type"),
        "tls_verification": "enabled",
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
