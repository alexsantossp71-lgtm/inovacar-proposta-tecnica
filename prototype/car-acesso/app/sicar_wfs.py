"""Cliente seguro para consulta paginada dos perímetros públicos do SICAR/SP via WFS."""
from __future__ import annotations

import json
import ssl
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

WFS_ENDPOINT = "https://geoserver.car.gov.br/geoserver/sicar/ows"
TLS_CONTEXT = ssl.create_default_context()
TLS_CONTEXT.maximum_version = ssl.TLSVersion.TLSv1_2
# O GeoServer SICAR usa parâmetros RSA/DH legados que falham no OpenSSL
# SECLEVEL=2 dos runtimes Debian. Reduzimos somente o nível de cifra deste
# endpoint público; verificação da cadeia e hostname continuam obrigatórias.
# Não usar CERT_NONE nem desativar check_hostname.
TLS_CONTEXT.set_ciphers("DEFAULT@SECLEVEL=1")
WFS_LAYER = "sicar:sicar_imoveis_sp"
WFS_SOURCE = "SICAR público · GeoServer · perímetros declarados de SP"
USER_AGENT = "InovaCAR/0.2 (+https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica)"


def _literal(value: str) -> str:
    """Escapa literal CQL sem aceitar fragmentos de expressão do usuário."""
    return "'" + value.replace("'", "''") + "'"


def fetch_property_perimeters(
    municipality: str,
    *,
    status: str | None = None,
    area_operator: str | None = None,
    area_hectares: float | None = None,
    limit: int = 100,
    offset: int = 0,
    timeout: int = 20,
    property_codes: list[str] | None = None,
) -> dict[str, Any]:
    """Consulta somente por município, nunca descarrega a camada estadual inteira."""
    name = municipality.strip()
    if not 2 <= len(name) <= 80 or any(ord(char) < 32 for char in name):
        raise ValueError("Município inválido.")
    if status is not None and status not in {"AT", "PE", "SU", "CA"}:
        raise ValueError("Situação CAR inválida.")
    if not 1 <= limit <= 100 or offset < 0 or offset > 100000:
        raise ValueError("Paginação WFS fora dos limites permitidos.")
    if area_operator is not None:
        if area_operator not in {">", "<", ">=", "<="} or area_hectares is None or not 0 < area_hectares <= 1_000_000:
            raise ValueError("Critério de área declarada inválido.")
    elif area_hectares is not None:
        raise ValueError("Informe também o operador para o filtro de área.")

    exact_code_lookup = property_codes is not None
    if exact_code_lookup:
        normalized_codes = list(dict.fromkeys(str(code).strip() for code in property_codes))
        if (
            not 1 <= len(normalized_codes) <= 100
            or len(normalized_codes) != len(property_codes)
            or any(
                not code or len(code) > 128 or any(ord(char) < 32 for char in code)
                for code in normalized_codes
            )
            or offset != 0
        ):
            raise ValueError("A lista de códigos CAR para recuperação WFS é inválida.")
        code_clause = (
            "cod_imovel = " + _literal(normalized_codes[0])
            if len(normalized_codes) == 1
            else "cod_imovel IN (" + ",".join(_literal(code) for code in normalized_codes) + ")"
        )
        clauses = [code_clause]
    else:
        clauses = ["municipio ILIKE " + _literal(name)]
    if status:
        clauses.append("status_imovel = " + _literal(status))
    if area_operator:
        clauses.append("area " + area_operator + " " + format(float(area_hectares), ".12g"))

    if exact_code_lookup:
        # O SICAR WFS 1.0.0 responde mais rápido à busca pontual por cod_imovel.
        # Não solicita contagem, ordenação ou paginação: apenas até duas feições
        # para confirmar unicidade e recuperar a geometria exata.
        params = {
            "service": "WFS",
            "version": "1.0.0",
            "request": "GetFeature",
            "typeName": WFS_LAYER,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "maxFeatures": str(limit),
            "CQL_FILTER": " AND ".join(clauses),
        }
    else:
        params = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": WFS_LAYER,
            "outputFormat": "application/json",
            "srsName": "EPSG:4326",
            "count": str(limit),
            "startIndex": str(offset),
            "sortBy": "area D",
            "CQL_FILTER": " AND ".join(clauses),
        }
    url = WFS_ENDPOINT + "?" + urlencode(params)
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout, context=TLS_CONTEXT) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        error = RuntimeError(f"Serviço público SICAR respondeu HTTP {exc.code}.")
        error.reason_code = "wfs_http_" + str(exc.code)
        raise error from exc
    except (URLError, TimeoutError) as exc:
        error = RuntimeError("Serviço público SICAR indisponível ou sem resposta no prazo.")
        error.reason_code = "wfs_transport_error"
        raise error from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        error = RuntimeError("Serviço público SICAR retornou uma resposta inválida.")
        error.reason_code = "wfs_invalid_response"
        raise error from exc
    if payload.get("type") != "FeatureCollection" or not isinstance(payload.get("features"), list):
        error = RuntimeError("Resposta WFS não é uma FeatureCollection GeoJSON válida.")
        error.reason_code = "wfs_invalid_feature_collection"
        raise error
    features = []
    for feature in payload["features"]:
        if not isinstance(feature, dict) or not isinstance(feature.get("geometry"), dict):
            continue
        props = feature.get("properties") or {}
        code = props.get("cod_imovel")
        if not code:
            continue
        features.append({"type": "Feature", "geometry": feature["geometry"], "properties": {
            "cod_imovel": str(code),
            "municipio": props.get("municipio") or name,
            "uf": props.get("uf") or "SP",
            "status_imovel": props.get("status_imovel"),
            "tipo_imovel": props.get("tipo_imovel"),
            "condicao": props.get("condicao"),
            "declared_area_ha": props.get("area"),
            "feature_kind": "property_perimeter",
            "dataset_id": "sicar_wfs_sp",
            "source_file": WFS_SOURCE,
        }})
    matched = payload.get("numberMatched", payload.get("totalFeatures", len(features)))
    try:
        matched = int(matched)
    except (TypeError, ValueError):
        matched = len(features)
    return {"type": "FeatureCollection", "features": features, "number_matched": matched, "number_returned": len(features), "limit": limit, "offset": offset, "source": WFS_SOURCE, "layer": WFS_LAYER, "crs": "EPSG:4326", "notice": "Perímetros declarados no CAR; não equivalem a certificação fundiária ou validação oficial da geometria."}
