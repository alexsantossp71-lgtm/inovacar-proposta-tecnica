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

    execution = request_json(
        "/api/v1/search/execute",
        payload={"question": "Encontre imóveis ativos em Campinas"},
    )
    require(execution.get("execution_status") == "completed_with_limits",
            f"execução real da busca não foi concluída: {execution.get('execution_status')}")
    results = execution.get("results")
    require(isinstance(results, dict), "a busca não retornou resultados estruturados")
    require(results.get("type") == "FeatureCollection", "a busca não retornou uma FeatureCollection")
    require(isinstance(results.get("features"), list), "a lista de feições não está presente")
    require(isinstance(results.get("bi"), dict), "o BI da pesquisa não foi produzido")
    sensitive_names = {"cpf", "cnpj", "nome", "proprietario", "proprietário",
                       "possuidor", "email", "telefone"}
    exposed = sorted({
        key for feature in results["features"]
        for key in (feature.get("properties") or {})
        if str(key).casefold() in sensitive_names
    })
    require(not exposed, f"campos pessoais explícitos encontrados na resposta: {exposed}")
    checks.append("live_search_execution_and_response_shape")
    checks.append("no_explicit_personal_identifier_fields")

    print(json.dumps({
        "status": "passed",
        "base_url": BASE_URL,
        "checks": checks,
        "execution_status": execution.get("execution_status"),
        "returned_features": len(results["features"]),
        "perimeter_complete": results.get("property_perimeter_complete"),
        "bi_complete": (results.get("bi") or {}).get("complete"),
        "note": "Smoke test de leitura; não comprova cobertura integral nem total de imóveis únicos.",
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
