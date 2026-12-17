"""Adaptador ArcGIS REST para perímetros públicos do CAR publicados pelo IBAMA.

A camada é uma fonte alternativa ao WFS SICAR. TLS/certificados são verificados
pelo contexto SSL padrão. A seleção nacional usa IDs oficiais por UF; o município
é resolvido pelo IBGE antes da consulta.
"""
from __future__ import annotations

import json
import ssl
import unicodedata
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote_plus
from urllib.request import Request, urlopen

SERVICE_ROOT = (
    "https://pamgia.ibama.gov.br/server/rest/services/CAR_NACIONAL/"
    "Cadastro_Ambiental_Rural__%C3%81rea_Im%C3%B3vel_/FeatureServer"
)
# IDs publicados no serviço oficial CAR_NACIONAL do IBAMA.
LAYER_ID_BY_UF = {
    "TO": 0, "SP": 1, "SE": 2, "SC": 3, "RS": 4, "RR": 5, "RO": 6,
    "RN": 7, "RJ": 8, "PR": 9, "PI": 10, "PE": 11, "PB": 12, "PA": 13,
    "MT": 14, "MS": 15, "MG": 16, "MA": 17, "GO": 18, "ES": 19,
    "DF": 20, "CE": 21, "BA": 22, "AP": 23, "AM": 24, "AL": 25, "AC": 26,
}
SOURCE = "IBAMA · CAR_NACIONAL · Cadastro Ambiental Rural (Área Imóvel)"
USER_AGENT = "InovaCAR/0.4 (+https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica)"
TLS_CONTEXT = ssl.create_default_context()


def _normalize_municipality(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char)).strip()


def resolve_municipality_uf(municipality: str, *, timeout: int = 8) -> str:
    """Resolve município pela API oficial do IBGE; falha se o nome for ambíguo."""
    name = municipality.strip()
    if not 2 <= len(name) <= 80:
        raise ValueError("Município inválido para resolução nacional.")
    url = "https://servicodados.ibge.gov.br/api/v1/localidades/municipios?nome=" + quote_plus(name)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout, context=TLS_CONTEXT) as response:
            matches = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        raise RuntimeError("Não foi possível resolver o município na API oficial do IBGE.") from exc
    exact = [
        item for item in matches if isinstance(item, dict)
        and _normalize_municipality(str(item.get("nome", ""))) == _normalize_municipality(name)
        and isinstance(item.get("microrregiao"), dict)
        and isinstance(item["microrregiao"].get("mesorregiao"), dict)
        and isinstance(item["microrregiao"]["mesorregiao"].get("UF"), dict)
    ]
    states = {item["microrregiao"]["mesorregiao"]["UF"].get("sigla") for item in exact}
    states.discard(None)
    if len(states) != 1:
        raise ValueError("Município não encontrado de forma única. Informe também a UF para evitar consultar a camada errada.")
    uf = states.pop()
    if uf not in LAYER_ID_BY_UF:
        raise ValueError("A camada CAR do IBAMA não está publicada para a UF identificada.")
    return uf


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def fetch_property_perimeters(
    municipality: str,
    *,
    uf: str = "SP",
    status: str | None = None,
    area_operator: str | None = None,
    area_hectares: float | None = None,
    limit: int = 100,
    offset: int = 0,
    timeout: int = 25,
    property_codes: list[str] | None = None,
    bbox: tuple[float, float, float, float] | None = None,
    return_geometry: bool = True,
    include_count: bool = True,
    generalization_tolerance: float | None = None,
) -> dict[str, Any]:
    """Consulta polígonos CAR por município e filtros declaratórios."""
    name = municipality.strip()
    uf = uf.strip().upper()
    if not 2 <= len(name) <= 80 or any(ord(c) < 32 for c in name):
        raise ValueError("Município inválido.")
    if uf not in LAYER_ID_BY_UF:
        raise ValueError("UF ainda não habilitada no adaptador ArcGIS.")
    if status is not None and status not in {"AT", "PE", "SU", "CA"}:
        raise ValueError("Situação CAR inválida.")
    if not 1 <= limit <= 2000 or offset < 0 or offset > 100000:
        raise ValueError("Paginação ArcGIS fora dos limites permitidos.")
    if generalization_tolerance is not None and (not isinstance(generalization_tolerance, (int, float)) or not 0 < generalization_tolerance <= 0.01):
        raise ValueError("Tolerância de simplificação geométrica inválida.")
    if area_operator is not None:
        if area_operator not in {">", "<", ">=", "<="} or area_hectares is None or not 0 < area_hectares <= 1_000_000:
            raise ValueError("Critério de área declarada inválido.")
    elif area_hectares is not None:
        raise ValueError("Informe também o operador para o filtro de área.")
    if property_codes is not None:
        if not property_codes or len(property_codes) > 10000:
            raise ValueError("A lista de códigos CAR deve conter entre 1 e 10.000 itens.")
        normalized_codes = list(dict.fromkeys(str(code).strip() for code in property_codes))
        if len(normalized_codes) != len(property_codes) or any(
            not code or len(code) > 128 or any(ord(char) < 32 for char in code)
            for code in normalized_codes
        ):
            raise ValueError("A lista de códigos CAR contém valores inválidos ou duplicados.")
    else:
        normalized_codes = None

    if bbox is not None:
        if (len(bbox) != 4 or any(not isinstance(v, (int, float)) or not __import__("math").isfinite(v) for v in bbox)
                or not -180 <= bbox[0] < bbox[2] <= 180 or not -90 <= bbox[1] < bbox[3] <= 90):
            raise ValueError("Caixa geográfica inválida; informe min_lon,min_lat,max_lon,max_lat em EPSG:4326.")
    if not isinstance(return_geometry, bool) or not isinstance(include_count, bool):
        raise ValueError("Opções de geometria ou contagem inválidas.")

    clauses = ["UPPER(nom_municipio) = UPPER(" + _sql_literal(name) + ")"]
    if status:
        clauses.append("ind_status_imovel = " + _sql_literal(status))
    if area_operator:
        clauses.append("num_area_imovel " + area_operator + " " + format(float(area_hectares), ".12g"))
    if normalized_codes is not None:
        clauses.append("cod_imovel IN (" + ",".join(_sql_literal(code) for code in normalized_codes) + ")")

    layer_id = LAYER_ID_BY_UF[uf]
    params = {
        "where": " AND ".join(clauses),
        "outFields": "cod_imovel,nom_municipio,cod_uf,ind_status_imovel,ind_tipo_imovel,num_area_imovel,num_modulo_fiscal,dat_atualizacao,dt_carga,ultimo_valido",
        "returnGeometry": "true" if return_geometry else "false",
        "outSR": "4326",
        "f": "geojson",
        "resultRecordCount": str(limit),
        "resultOffset": str(offset),
        "orderByFields": "num_area_imovel DESC",
    }
    if bbox is not None:
        params.update({
            "geometry": json.dumps({"xmin": bbox[0], "ymin": bbox[1], "xmax": bbox[2], "ymax": bbox[3]}, separators=(",", ":")),
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
        })
        if generalization_tolerance is not None:
            params["maxAllowableOffset"] = format(float(generalization_tolerance), ".12g")
    endpoint = f"{SERVICE_ROOT}/{layer_id}/query"
    headers = {"User-Agent": USER_AGENT, "Accept": "application/geo+json,application/json"}
    # A lista de códigos CAR pode ultrapassar o limite prático de uma URL GET.
    # POST mantém o filtro no servidor e evita baixar polígonos que serão descartados.
    if normalized_codes is not None:
        request = Request(endpoint, data=urlencode(params).encode("utf-8"), headers=headers, method="POST")
    else:
        request = Request(endpoint + "?" + urlencode(params), headers=headers)
    try:
        with urlopen(request, timeout=timeout, context=TLS_CONTEXT) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Serviço ArcGIS do IBAMA respondeu HTTP {exc.code}.") from exc
    except (URLError, TimeoutError) as exc:
        raise RuntimeError("Serviço ArcGIS do IBAMA indisponível ou sem resposta no prazo.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Serviço ArcGIS do IBAMA retornou resposta inválida.") from exc

    if payload.get("error"):
        raise RuntimeError("Serviço ArcGIS do IBAMA retornou erro de consulta.")
    if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
        raise RuntimeError("Resposta ArcGIS não é uma FeatureCollection GeoJSON válida.")

    features = []
    for feature in payload["features"]:
        if not isinstance(feature, dict) or (return_geometry and not isinstance(feature.get("geometry"), dict)):
            continue
        attrs = feature.get("properties") or {}
        code = attrs.get("cod_imovel")
        if not code:
            continue
        features.append({
            "type": "Feature",
            "geometry": feature.get("geometry"),
            "properties": {
                "cod_imovel": str(code),
                "municipio": attrs.get("nom_municipio") or name,
                "uf": attrs.get("cod_uf") or uf,
                "status_imovel": attrs.get("ind_status_imovel"),
                "tipo_imovel": attrs.get("ind_tipo_imovel"),
                "declared_area_source_value": attrs.get("num_area_imovel"),
                "declared_area_unit": "not_verified",
                "num_modulo_fiscal": attrs.get("num_modulo_fiscal"),
                "updated_at": attrs.get("dat_atualizacao"),
                "loaded_at": attrs.get("dt_carga"),
                "ultimo_valido": attrs.get("ultimo_valido"),
                "feature_kind": "property_perimeter",
                "dataset_id": f"ibama_car_arcgis_{uf.lower()}",
                "source_file": SOURCE,
            },
        })

    number_matched = None
    try:
        if not include_count:
            raise StopIteration
        count_params = {"where": params["where"], "returnCountOnly": "true", "f": "json"}
        if normalized_codes is not None:
            count_request = Request(
                endpoint, data=urlencode(count_params).encode("utf-8"),
                headers={**headers, "Accept": "application/json"}, method="POST",
            )
        else:
            count_url = endpoint + "?" + urlencode(count_params)
            count_request = Request(count_url, headers={**headers, "Accept": "application/json"})
        with urlopen(count_request, timeout=timeout, context=TLS_CONTEXT) as count_response:
            count_payload = json.loads(count_response.read().decode("utf-8"))
        if isinstance(count_payload.get("count"), int):
            number_matched = count_payload["count"]
    except StopIteration:
        number_matched = None
    except Exception:
        # A consulta espacial continua válida mesmo quando a contagem agregada falha.
        number_matched = None
    exceeded = bool(payload.get("exceededTransferLimit"))
    return {
        "type": "FeatureCollection",
        "features": features,
        "number_matched": number_matched,
        "number_returned": len(features),
        "limit": limit,
        "offset": offset,
        "has_more": exceeded or (number_matched is not None and offset + len(features) < number_matched),
        "source": SOURCE,
        "service_url": f"{SERVICE_ROOT}/{layer_id}",
        "layer": f"car_publico_{uf.lower()}_a",
        "crs": "EPSG:4326",
        "notice": "Perímetros CAR são geometrias declaradas; não equivalem a título de propriedade, certificação fundiária ou validação ambiental.",
    }
