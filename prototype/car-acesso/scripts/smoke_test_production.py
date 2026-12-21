#!/usr/bin/env python3
"""Read-only production smoke test for the public InovaCAR API."""
from __future__ import annotations

import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE_URL = os.environ.get(
    "INOVACAR_API_BASE_URL",
    "https://inovacar-proposta-tecnica.vercel.app",
).rstrip("/")
TIMEOUT_SECONDS = 120
RETRIES = 3


def request_json(path: str, *, payload: dict | None = None) -> dict:
    url = f"{BASE_URL}{path}"
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = Request(url, data=data, headers=headers, method="GET" if data is None else "POST")
    last_error: Exception | None = None
    for attempt in range(RETRIES):
        try:
            with urlopen(req, timeout=TIMEOUT_SECONDS) as response:
                if response.status != 200:
                    raise RuntimeError(f"{path}: HTTP {response.status}")
                result = json.loads(response.read().decode("utf-8"))
                if not isinstance(result, dict):
                    raise RuntimeError(f"{path}: resposta não é um objeto JSON")
                return result
        except HTTPError as exc:
            last_error = exc
            if exc.code not in {502, 503, 504} or attempt == RETRIES - 1:
                detail = exc.read(1200).decode("utf-8", errors="replace")
                raise RuntimeError(f"{path}: HTTP {exc.code}: {detail}") from exc
        except (URLError, TimeoutError) as exc:
            last_error = exc
            if attempt == RETRIES - 1:
                raise RuntimeError(f"{path}: falha de rede/timeout: {exc}") from exc
        time.sleep(2 ** attempt)
    raise RuntimeError(f"{path}: falha sem resposta: {last_error}")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    checks: list[str] = []

    health = request_json("/api/v1/health")
    require(health.get("status") == "ok", "API/PostGIS não está saudável")
    require(health.get("backend") == "postgis", "produção não está usando PostGIS")
    checks.append("health_postgis")

    source = request_json("/api/v1/search/source-health?municipality=Campinas")
    require(source.get("status") == "available", "fonte CAR indisponível para Campinas")
    require(source.get("municipality_tested") == "Campinas", "diagnóstico não corresponde a Campinas")
    require(source.get("uf_tested") == "SP", "diagnóstico não resolveu SP")
    checks.append("car_source_health")

    interpretation = request_json(
        "/api/v1/search/interpret",
        payload={"question": "Quantas propriedades têm mais de 100 hectares?"},
    )
    require(interpretation.get("catalog_available") is True, "catálogo semântico indisponível")
    require(interpretation.get("executable") is True, "busca padrão não foi considerada executável")
    criteria = interpretation.get("criteria") or []
    municipality = next((item for item in criteria if item.get("concept") == "municipality"), None)
    area = next((item for item in criteria if item.get("concept") == "property_area"), None)
    require(municipality is not None, "a interpretação não incluiu município")
    require(municipality.get("value") == "Campinas", "o escopo padrão não resolveu Campinas")
    require(municipality.get("status") == "default", "o escopo Campinas não foi identificado como padrão")
    require(area is not None and area.get("operator") == "gt" and area.get("value") == 100,
            "o critério de área > 100 ha não foi interpretado corretamente")
    require(area.get("measurement_method") == "unioned_perimeter_geometry_epsg_6933",
            "a área não está vinculada ao método geométrico validado")
    checks.append("natural_language_default_scope")

    sensitive_names = {"cpf", "cnpj", "nome", "proprietario", "proprietário",
                       "possuidor", "email", "telefone"}

    def run_search(question: str) -> dict:
        response = request_json("/api/v1/search/execute", payload={"question": question})
        require(response.get("execution_status") == "completed_with_limits",
                f"execução real da busca não foi concluída: {response.get('execution_status')}")
        data = response.get("results")
        require(isinstance(data, dict), "a busca não retornou resultados estruturados")
        require(data.get("type") == "FeatureCollection", "a busca não retornou uma FeatureCollection")
        require(isinstance(data.get("features"), list), "features não é uma lista")
        require(isinstance(data.get("property_profiles"), list), "perfis de imóveis não estão presentes")
        require(isinstance(data.get("bi"), dict), "o BI da pesquisa não foi produzido")
        require(data.get("property_perimeter_complete") is True, "perímetros não foram declarados completos")
        require(data.get("property_identity_complete") is True, "identidade dos imóveis não foi declarada completa")
        require(data["bi"].get("complete") is True, "BI não foi marcado como completo")
        payload = {"features": data["features"], "property_profiles": data["property_profiles"]}
        exposed = sorted({
            key for collection in (payload["features"], payload["property_profiles"])
            for item in collection
            for key in (item.get("properties") or item).keys()
            if str(key).casefold() in sensitive_names
        })
        require(not exposed, f"campos pessoais explícitos encontrados na resposta: {exposed}")
        return response

    status_result = run_search("Encontre imóveis ativos em Campinas")
    status_data = status_result["results"]
    require(status_data.get("distinct_property_codes", 0) > 0,
            "busca de imóveis ativos concluiu sem identificar códigos CAR")

    area_result = run_search("Encontre imóveis com mais de 1 hectare")
    area_data = area_result["results"]
    require(area_data.get("distinct_property_codes", 0) > 0,
            "busca geométrica > 1 ha concluiu sem identificar códigos CAR")
    require(area_data.get("property_perimeter_filtered_count", 0) > 0,
            "filtro geométrico > 1 ha não retornou perímetros")
    checks.append("live_search_and_property_profiles")
    checks.append("live_geometric_area_filter")
    checks.append("no_explicit_personal_identifier_fields")

    def summary(response: dict) -> dict:
        data = response["results"]
        bi = data["bi"]
        return {
            "execution_status": response.get("execution_status"),
            "perimeter_source": data.get("perimeter_source"),
            "perimeter_returned_count": data.get("property_perimeter_returned_count"),
            "distinct_property_codes": data.get("distinct_property_codes"),
            "property_profiles_count": len(data.get("property_profiles") or []),
            "thematic_feature_count": len(data.get("features") or []),
            "eligible_dataset_count": data.get("eligible_dataset_count"),
            "bi_denominator": bi.get("denominator"),
            "bi_complete": bi.get("complete"),
            "perimeter_complete": data.get("property_perimeter_complete"),
        }

    print(json.dumps({
        "status": "passed",
        "base_url": BASE_URL,
        "checks": checks,
        "declared_status_search": summary(status_result),
        "geometric_area_search": summary(area_result),
        "note": "Smoke test de leitura; não comprova cobertura integral nem total de imóveis únicos.",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
