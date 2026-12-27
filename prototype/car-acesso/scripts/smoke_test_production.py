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

    ai_configuration = request_json("/api/v1/ai/status")
    require(ai_configuration.get("provider") == "groq", "provedor de IA inesperado")
    if ai_configuration.get("configured") is True:
        ai_result = request_json(
            "/api/v1/ai/interpret",
            payload={"question": "Imóveis com mais de 20 hectares em Campinas"},
        )
        require(
            ai_result.get("ai_status") == "used",
            "Groq configurado, mas falhou: "
            + json.dumps({
                "model": ai_result.get("ai_model"),
                "error_type": ai_result.get("ai_error_type"),
                "error_code": ai_result.get("ai_error_code"),
            }, ensure_ascii=False),
        )
        normalized_question = ai_result.get("normalized_question")
        require(isinstance(normalized_question, str) and "20" in normalized_question,
                "normalização Groq perdeu o valor numérico da consulta")
        ai_interpretation = request_json(
            "/api/v1/search/interpret",
            payload={"question": normalized_question},
        )
        ai_criteria = ai_interpretation.get("criteria") or []
        ai_municipality = next(
            (item for item in ai_criteria if item.get("concept") == "municipality"), None
        )
        ai_area = next(
            (item for item in ai_criteria if item.get("concept") == "property_area"), None
        )
        require(ai_interpretation.get("executable") is True,
                "a pergunta normalizada pelo Groq não gerou plano executável")
        require(ai_municipality is not None and ai_municipality.get("value") == "Campinas",
                "a normalização Groq alterou o município")
        require(ai_area is not None and ai_area.get("operator") == "gt"
                and ai_area.get("value") == 20,
                "a normalização Groq alterou o filtro de área")
        checks.append("groq_live_normalization_to_deterministic_plan")
    else:
        checks.append("groq_not_configured_deterministic_fallback")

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

    explicit = request_json(
        "/api/v1/search/interpret",
        payload={"question": "Encontre imóveis com mais de 100 hectares em Valinhos"},
    )
    explicit_criteria = explicit.get("criteria") or []
    explicit_municipality = next(
        (item for item in explicit_criteria if item.get("concept") == "municipality"), None
    )
    explicit_area = next(
        (item for item in explicit_criteria if item.get("concept") == "property_area"), None
    )
    require(explicit_municipality is not None, "município explícito não foi interpretado")
    require(explicit_municipality.get("value") == "Valinhos",
            "o município explícito foi substituído pelo padrão Campinas")
    require(explicit_municipality.get("status") == "candidate",
            "o município explícito foi marcado incorretamente como padrão")
    require("scope_resolution" not in explicit_municipality,
            "município explícito recebeu resolução de escopo padrão")
    require(explicit_area is not None and explicit_area.get("operator") == "gt"
            and explicit_area.get("value") == 100,
            "o filtro de área foi perdido na consulta com município explícito")
    checks.append("explicit_municipality_overrides_default")

    # Executa primeiro a consulta que reproduziu a falha relatada pelo usuário.
    small_area_execution = request_json(
        "/api/v1/search/execute",
        payload={"question": "Quantos imóveis têm menos de 3 hectares?"},
    )
    small_area_status = small_area_execution.get("execution_status")
    if small_area_status == "completed_with_limits":
        small_results = small_area_execution.get("results")
        require(isinstance(small_results, dict), "busca por <3 ha não retornou resultados estruturados")
        require(small_results.get("type") == "FeatureCollection",
                "busca por <3 ha não retornou FeatureCollection")
        for profile in small_results.get("property_profiles") or []:
            measured = profile.get("perimeter_area_ha")
            require(measured is not None and float(measured) < 3,
                    "a busca por <3 ha retornou perfil sem área válida ou acima do limite")
        checks.append("live_geometric_area_filter_lt_3ha")
    elif small_area_status == "area_filter_incomplete_source":
        require(small_area_execution.get("results") is None,
                "fonte incompleta apresentou resultados parciais para filtro <3 ha")
        checks.append("lt_3ha_fails_closed_on_incomplete_source")
    elif small_area_status == "area_calculation_failed":
        diagnostic = small_area_execution.get("area_calculation_diagnostic") or {}
        raise RuntimeError(
            "busca real por <3 ha falhou no cálculo geométrico: "
            + json.dumps({
                "stage": diagnostic.get("stage"),
                "reason_code": diagnostic.get("reason_code"),
                "error_type": diagnostic.get("error_type"),
                "primary_error_type": diagnostic.get("primary_error_type"),
                "fallback_error_type": diagnostic.get("fallback_error_type"),
                "primary_reason_code": diagnostic.get("primary_reason_code"),
                "fallback_reason_code": diagnostic.get("fallback_reason_code"),
                "primary_cause_type": diagnostic.get("primary_cause_type"),
                "primary_geometry_type": diagnostic.get("primary_geometry_type"),
                "primary_coordinates_type": diagnostic.get("primary_coordinates_type"),
                "primary_parse_cause_type": diagnostic.get("primary_parse_cause_type"),
                "primary_parse_cause_reason": diagnostic.get("primary_parse_cause_reason"),
                "fallback_cause_type": diagnostic.get("fallback_cause_type"),
                "fallback_transport_reason_type": diagnostic.get("fallback_transport_reason_type"),
                "fallback_transport_errno": diagnostic.get("fallback_transport_errno"),
            }, ensure_ascii=False)
        )
    else:
        raise RuntimeError(
            f"busca real por <3 ha terminou em estado inesperado: {small_area_status}"
        )

    area_execution = request_json(
        "/api/v1/search/execute",
        payload={"question": "Quantas propriedades têm mais de 100 hectares?"},
    )
    area_status = area_execution.get("execution_status")
    if area_status == "completed_with_limits":
        area_results = area_execution.get("results")
        require(isinstance(area_results, dict), "busca por área não retornou resultados estruturados")
        require(area_results.get("type") == "FeatureCollection",
                "busca por área não retornou FeatureCollection")
        area_criteria = area_execution.get("criteria") or []
        area_municipality = next(
            (item for item in area_criteria if item.get("concept") == "municipality"), None
        )
        require(area_municipality is not None and area_municipality.get("value") == "Campinas"
                and area_municipality.get("status") == "default",
                "execução por área não preservou o escopo padrão Campinas")
        area_profiles = area_results.get("property_profiles") or []
        for profile in area_profiles:
            measured = profile.get("perimeter_area_ha")
            require(measured is not None and float(measured) > 100,
                    "a busca por >100 ha retornou perfil sem área válida ou abaixo do limite")
        checks.append("live_geometric_area_filter_gt_100ha")
    elif area_status == "area_filter_incomplete_source":
        require(area_execution.get("results") is None,
                "fonte incompleta apresentou resultados parciais para filtro de área")
        checks.append("area_filter_fails_closed_on_incomplete_source")
    elif area_status == "area_calculation_failed":
        diagnostic = area_execution.get("area_calculation_diagnostic") or {}
        raise RuntimeError(
            "busca real por >100 ha falhou no cálculo geométrico: "
            + json.dumps({
                "stage": diagnostic.get("stage"),
                "reason_code": diagnostic.get("reason_code"),
                "error_type": diagnostic.get("error_type"),
            }, ensure_ascii=False)
        )
    else:
        raise RuntimeError(f"busca real por >100 ha terminou em estado inesperado: {area_status}")

    app_interpretation = request_json(
        "/api/v1/search/interpret",
        payload={"question": "Encontre imóveis com APP declarada"},
    )
    app_criteria = app_interpretation.get("criteria") or []
    app_municipality = next(
        (item for item in app_criteria if item.get("concept") == "municipality"), None
    )
    require(app_municipality is not None and app_municipality.get("value") == "Campinas"
            and app_municipality.get("status") == "default",
            "busca por APP sem município não recebeu escopo padrão Campinas")
    require(app_interpretation.get("executable") is True,
            "busca por APP declarada não foi considerada executável")
    checks.append("declared_app_default_scope")

    app_execution = request_json(
        "/api/v1/search/execute",
        payload={"question": "Encontre imóveis com APP declarada"},
    )
    app_status = app_execution.get("execution_status")
    if app_status == "completed_with_limits":
        app_results = app_execution.get("results")
        require(isinstance(app_results, dict), "busca APP não retornou resultados estruturados")
        app_filter = app_results.get("declared_app_filter") or {}
        require(app_filter.get("applied") is True,
                "execução não confirmou aplicação do filtro de APP declarada")
        require(app_results.get("property_perimeter_query_scope") == "declared_app_car_codes",
                "perímetros não foram limitados aos códigos CAR com APP declarada")
        checks.append("live_declared_app_filter")
    elif app_status == "app_declaration_source_incomplete":
        require(app_execution.get("results") is None,
                "camada APP incompleta apresentou resultados parciais")
        checks.append("app_filter_fails_closed_on_incomplete_source")
    elif app_status == "perimeter_source_unavailable":
        require(app_execution.get("results") is None,
                "fonte de perímetros indisponível apresentou resultados parciais")
        checks.append("app_filter_fails_closed_on_unavailable_perimeters")
    else:
        raise RuntimeError(f"busca real por APP terminou em estado inesperado: {app_status}")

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
