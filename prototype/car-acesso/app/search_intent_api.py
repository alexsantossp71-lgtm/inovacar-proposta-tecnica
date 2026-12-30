"""Interpretação determinística inicial de perguntas territoriais.

Este módulo NÃO executa consultas nem usa IA. Ele converte padrões explícitos
em critérios candidatos e marca como não avaliáveis conceitos sem fonte validada.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform as transform_geometry, unary_union
from shapely.validation import make_valid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.postgis import connect, dsn_configured, query_features, query_app_theme_index
from app.semantic_catalog import build_semantic_catalog
from app.search_plan import build_search_plan
from app.source_orchestration import (
    build_source_registry,
    select_sources_for_plan,
    validated_coverage_metadata,
)
from app.sicar_wfs import fetch_property_perimeters as fetch_wfs_property_perimeters
from app.sicar_arcgis import fetch_property_perimeters as fetch_arcgis_property_perimeters, resolve_municipality_uf
from app.import_ibge_districts import TARGET_DISTRICTS

router = APIRouter(prefix="/api/v1/search", tags=["Pesquisa territorial"])
SOURCE_HEALTH_TIMEOUT_SECONDS = 20


def _safe_area_recovery_diagnostic(exc: Exception, stage: str) -> dict[str, Any]:
    """Classifica falhas de recuperação sem expor URL, código CAR ou mensagem bruta."""
    message = str(exc)
    normalized_message = message.casefold()
    cause = exc.__cause__
    cause_type = type(cause).__name__ if cause is not None else None
    stage = getattr(exc, "stage", stage)
    diagnostic: dict[str, Any] = {
        "reason_code": getattr(exc, "reason_code", "recovery_failed"),
        "stage": stage,
        "error_type": type(exc).__name__,
    }
    if cause_type == "HTTPError":
        diagnostic["reason_code"] = "upstream_http_error"
        status = getattr(cause, "code", None)
        if isinstance(status, int) and 100 <= status <= 599:
            diagnostic["upstream_status"] = status
    elif cause_type in {"URLError", "TimeoutError", "socket.timeout"}:
        diagnostic["reason_code"] = "upstream_transport_error"
        transport_reason = getattr(cause, "reason", None)
        if transport_reason is not None:
            diagnostic["transport_reason_type"] = type(transport_reason).__name__
            transport_errno = getattr(transport_reason, "errno", None)
            if isinstance(transport_errno, int):
                diagnostic["transport_errno"] = transport_errno
    elif "indisponível ou sem resposta" in normalized_message:
        diagnostic["reason_code"] = "upstream_unavailable_or_timeout"
    elif "resposta inválida" in normalized_message:
        diagnostic["reason_code"] = "upstream_invalid_response"
    elif "featurecollection" in normalized_message:
        diagnostic["reason_code"] = "upstream_invalid_feature_collection"
    elif "não confirmou uma geometria única" in normalized_message:
        diagnostic["reason_code"] = "fallback_match_not_unique"
    elif "validação topológica" in normalized_message:
        diagnostic["reason_code"] = "fallback_geometry_invalid"
    elif "não há código car" in normalized_message:
        diagnostic["reason_code"] = "fallback_car_code_missing"
    elif "não pôde ser interpretada" in normalized_message:
        diagnostic["reason_code"] = "fallback_geometry_parse_failed"
    elif "não equivale a uma geometria poligonal" in normalized_message:
        diagnostic["reason_code"] = "fallback_geometry_not_polygon"
    elif stage == "geometry_calculation" and type(exc).__name__ in {"GEOSException", "TopologicalError"}:
        diagnostic["reason_code"] = "geometry_engine_error"
    elif stage == "geometry_recovery" and type(exc).__name__ in {"GEOSException", "TopologicalError"}:
        diagnostic["reason_code"] = "fallback_geometry_engine_error"
    elif "respondeu http" in normalized_message:
        diagnostic["reason_code"] = "upstream_http_error"
        import re
        match = re.search(r"HTTP (\d{3})", message)
        if match:
            diagnostic["upstream_status"] = int(match.group(1))
    # As classes das duas fontes são úteis para operação e permanecem sanitizadas:
    # nunca incluir mensagens, URLs, códigos CAR ou payloads retornados pelos provedores.
    for attribute in (
        "primary_error_type", "fallback_error_type", "primary_reason_code",
        "fallback_reason_code", "primary_cause_type", "primary_geometry_type",
        "primary_coordinates_type", "primary_parse_cause_type",
        "primary_parse_cause_reason", "fallback_cause_type",
        "fallback_transport_reason_type",
    ):
        error_type = getattr(exc, attribute, None)
        if (
            isinstance(error_type, str) and error_type and len(error_type) <= 80
            and all(char.isalnum() or char == "_" for char in error_type)
        ):
            diagnostic[attribute] = error_type
    transport_errno = getattr(exc, "fallback_transport_errno", None)
    if isinstance(transport_errno, int):
        diagnostic["fallback_transport_errno"] = transport_errno
    return diagnostic


class InterpretRequest(BaseModel):
    question: str = Field(min_length=5, max_length=2000)


class PropertyPerimeterViewportRequest(BaseModel):
    municipality: str = Field(min_length=2, max_length=80)
    property_codes: list[str] = Field(min_length=1, max_length=10000)
    bbox: tuple[float, float, float, float]
    limit: int = Field(default=1000, ge=1, le=1000)
    zoom: int = Field(default=10, ge=8, le=20)


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def _catalog() -> dict[str, Any]:
    if not dsn_configured():
        return {
            "available": False,
            "concepts": {},
            "source_registry": build_source_registry([]),
        }
    with connect() as conn:
        rows = conn.execute(
            "SELECT metadata FROM car_datasets ORDER BY dataset_id"
        ).fetchall()
    datasets = [row[0] for row in rows]
    payload = build_semantic_catalog(datasets)
    return {
        "available": True,
        "concepts": {item["concept_id"]: item for item in payload["concepts"]},
        "source_registry": build_source_registry(datasets),
    }


def _structured_plan(interpretation: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    """Attach source decisions without claiming that any provider was called."""
    structured = build_search_plan(interpretation)
    registry = catalog.get("source_registry") or build_source_registry([])
    selection = select_sources_for_plan(structured, registry)
    if not catalog.get("available"):
        selection["status"] = "blocked_by_catalog"
        selection["decision_log"].append(
            "A execução permanece bloqueada porque os metadados locais do catálogo não estão disponíveis."
        )
    structured["source_selection"] = selection
    return structured


def interpret_question(question: str, catalog: dict[str, Any]) -> dict[str, Any]:
    """Extrai somente critérios reconhecidos por padrões explícitos e expõe lacunas."""
    text = _normalize(question)
    concepts = catalog.get("concepts", {})
    criteria: list[dict[str, Any]] = []
    unsupported: list[dict[str, str]] = []

    # Reconhece os seis distritos não centrais da malha IBGE 2022 de Campinas.
    # O reconhecimento serve para bloquear recortes ainda não validados, nunca para
    # transformar automaticamente a malha estatística em limite administrativo vigente.
    district_names: dict[str, str] = {}
    for district_code, district in TARGET_DISTRICTS.items():
        if district_code == "05":  # "Campinas" é também o nome do município.
            continue
        for district_name in [district.get("label", ""), *(district.get("aliases") or [])]:
            if district_name:
                district_names[district_name] = str(district.get("label") or district_name)
    district_pattern = "|".join(
        re.escape(name) for name in sorted(district_names, key=len, reverse=True)
    )
    neighborhood_match = re.search(
        rf"\b(?:(?:em|no|na|nos|nas)\s+|(?:no\s+)?distrito(?:\s+de)?\s+|bairro(?:\s+de)?\s+)({district_pattern})\b",
        question,
        re.IGNORECASE,
    )
    municipality = re.search(r"\b(?:em|no município de|no municipio de|na cidade de)\s+([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .'-]{1,60}?)(?:[,.;]|\s+(?:com|que|e|acima|abaixo|maior|menor|proximo|perto|ativos|ativas|ativo|ativa|pendentes|pendente|suspensos|suspensas|suspenso|suspensa|cancelados|canceladas|cancelado|cancelada)\b|$)", question, re.IGNORECASE)
    if municipality and not neighborhood_match:
        name = municipality.group(1).strip(" .,-")
        concept = concepts.get("municipality", {})
        criteria.append({
            "concept": "municipality",
            "value": name,
            "field": "municipio",
            "status": "candidate",
            "sources": concept.get("sources", []) if concept.get("available") else [{"dataset_id": "sicar_wfs_sp", "source": "SICAR público GeoServer WFS", "layer": "sicar:sicar_imoveis_sp"}],
            "definition": concept.get("definition") or "Município informado no perímetro declarado do CAR.",
            "caution": concept.get("caution") or "Nesta versão, o conector territorial está restrito à camada estadual de São Paulo.",
        })


    app_match = re.search(
        r"\b(?:com|que tenham?|possuam?|contendo|com evidencias? de)\s+(?:areas? de preservacao permanente|apps?(?: declarad[ao]s?)?)\b"
        r"|\b(?:apps?|areas? de preservacao permanente)\s+declarad[ao]s?\b",
        text,
    )
    if app_match:
        theme_concept = concepts.get("theme", {})
        criteria.append({
            "concept": "declared_app_presence",
            "value": True,
            "operator": "=",
            "field": "cod_imovel",
            "status": "candidate",
            "sources": theme_concept.get("sources", []),
            "definition": "Existência de ao menos uma feição de APP declarada no conjunto público do CAR, vinculada ao mesmo código CAR do imóvel.",
            "caution": (
                "Indica somente que há feição de APP declarada no CAR para o código consultado. "
                "Não comprova APP legal integral, validação pelo órgão ambiental, regularidade ou ausência de outras APPs."
            ),
        })

    area_range = re.search(
        r"\bentre\s*(\d+(?:[.,]\d+)?)\s*(?:ha|hectares?)?\s*(?:e|a)\s*(\d+(?:[.,]\d+)?)\s*(?:ha|hectares?)\b",
        text,
    )
    area = None if area_range else re.search(
        r"(pelo menos|no minimo|no mínimo|a partir de|maior ou igual a|até|ate|no maximo|no máximo|menor ou igual a|mais de|acima de|maior que|superior a|menos de|abaixo de|menor que|inferior a)\s*(\d+(?:[.,]\d+)?)\s*(?:ha|hectares?)\b",
        text,
    )
    if area_range:
        lower = float(area_range.group(1).replace(",", "."))
        upper = float(area_range.group(2).replace(",", "."))
        if lower <= 0 or upper <= 0 or lower > upper:
            unsupported.append({
                "concept": "property_area",
                "requested_value": {"minimum": lower, "maximum": upper},
                "operator": "within",
                "unit": "ha",
                "reason": "O intervalo precisa ter valores positivos e o limite mínimo não pode superar o máximo.",
            })
        else:
            criteria.append({
                "concept": "property_area",
                "value": {"minimum": lower, "maximum": upper},
                "operator": "within",
                "field": "perimeter_area_ha",
                "unit": "ha",
                "status": "candidate",
                "definition": "Área geométrica calculada a partir da união dos polígonos do perímetro CAR declarado; intervalo inclusivo.",
                "caution": "É uma medida calculada da geometria declarada, não a área documental declarada no SICAR nem uma certificação fundiária.",
                "measurement_method": "unioned_perimeter_geometry_epsg_6933",
            })
    elif area:
        phrase = area.group(1)
        operator = (
            "gte" if phrase in {"pelo menos", "no minimo", "no mínimo", "a partir de", "maior ou igual a"}
            else "lte" if phrase in {"até", "ate", "no maximo", "no máximo", "menor ou igual a"}
            else "gt" if phrase in {"mais de", "acima de", "maior que", "superior a"}
            else "lt"
        )
        value = float(area.group(2).replace(",", "."))
        if value <= 0:
            unsupported.append({
                "concept": "property_area",
                "requested_value": value,
                "operator": operator,
                "unit": "ha",
                "reason": "O limiar de área precisa ser maior que zero.",
            })
        else:
            criteria.append({
                "concept": "property_area",
                "value": value,
                "operator": operator,
                "field": "perimeter_area_ha",
                "unit": "ha",
                "status": "candidate",
                "definition": "Área geométrica calculada a partir da união dos polígonos do perímetro CAR declarado.",
                "caution": "É uma medida calculada da geometria declarada, não a área documental declarada no SICAR nem uma certificação fundiária.",
                "measurement_method": "unioned_perimeter_geometry_epsg_6933",
            })

    distance = re.search(
        r"(?:ate|a|num raio de)\s*(\d+(?:[.,]\d+)?)\s*(?:m|metros?)\s*(?:de|dos|das)\s*(?:cursos? d[’']agua|rios|hidrografia)",
        text,
    )
    if distance or any(term in text for term in ("perto de rios", "proximo de rios", "proximos de rios", "proximas de rios", "proximidade de rios", "perto de cursos d'agua", "cursos d'agua", "cursos dagua")):
        requested = float(distance.group(1).replace(",", ".")) if distance else None
        distance_phrase = distance.group(0) if distance else ""
        distance_operator = "lte" if distance and distance_phrase.startswith(("ate", "num raio de")) else "near"
        unsupported.append({
            "concept": "distance_to_hydrography",
            "requested_value": str(requested) if requested is not None else "não especificado",
            "operator": distance_operator,
            "unit": "m",
            "reason": (
                "Há conjuntos temáticos de hidrografia, mas ainda não foi validado "
                "um perímetro integral do imóvel para calcular a distância solicitada."
            ),
        })

    vegetation = re.search(
        r"(?:menos de|abaixo de|inferior a)\s*(\d+(?:[.,]\d+)?)\s*%",
        text,
    )
    if vegetation and any(term in text for term in ("vegetacao", "vegetal", "nativa")):
        unsupported.append({
            "concept": "native_vegetation_percentage",
            "requested_value": vegetation.group(1).replace(",", "."),
            "operator": "lt",
            "unit": "%",
            "reason": (
                "A presença de uma camada de vegetação não define, por si só, "
                "o percentual dentro do imóvel. Faltam perímetro validado, período "
                "e método de cálculo confirmados."
            ),
        })

    status_values = {
        "ativo": ("AT", "Ativo"), "ativa": ("AT", "Ativo"), "ativos": ("AT", "Ativo"), "ativas": ("AT", "Ativo"),
        "pendente": ("PE", "Pendente"), "pendentes": ("PE", "Pendente"),
        "suspenso": ("SU", "Suspenso"), "suspensa": ("SU", "Suspenso"), "suspensos": ("SU", "Suspenso"), "suspensas": ("SU", "Suspenso"),
        "cancelado": ("CA", "Cancelado"), "cancelada": ("CA", "Cancelado"), "cancelados": ("CA", "Cancelado"), "canceladas": ("CA", "Cancelado"),
    }
    requested_status = next(((code, label) for word, (code, label) in status_values.items() if re.search(r"\b" + word + r"\b", text)), None)
    if requested_status or any(term in text for term in ("situacao", "status")):
        concept = concepts.get("declared_status", {})
        if requested_status:
            criteria.append({"concept": "declared_status", "value": requested_status[0], "label": requested_status[1], "field": "status_imovel", "status": "candidate", "sources": concept.get("sources", []) if concept.get("available") else [{"dataset_id": "sicar_wfs_sp", "source": "SICAR público GeoServer WFS", "layer": "sicar:sicar_imoveis_sp"}], "definition": concept.get("definition") or "Situação declarada no CAR.", "caution": concept.get("caution") or "Situação cadastral declarada; não certifica regularidade ambiental ou fundiária."})
        else:
            unsupported.append({"concept": "declared_status", "requested_value": requested_status[1] if requested_status else "situação não especificada", "unit": "", "reason": "Informe ativo, pendente, suspenso ou cancelado; a situação é declaratória e não certifica regularidade."})

    # Inferência implícita somente com cobertura explícita, completa e validada.
    if not any(item["concept"] == "municipality" for item in criteria):
        local_sources = concepts.get("municipality", {}).get("sources", [])
        validated_sources = [
            (source, validated_coverage_metadata(source.get("coverage_metadata")))
            for source in local_sources
        ]
        validated_sources = [(source, metadata) for source, metadata in validated_sources if metadata]
        covered = {
            (meta["municipality"].casefold(), meta["uf"], meta["ibge_municipality_code"])
            for _, meta in validated_sources
        }
        if len(covered) == 1:
            key = next(iter(covered))
            inferred = next(meta["municipality"] for _, meta in validated_sources
                if (meta["municipality"].casefold(), meta["uf"], meta["ibge_municipality_code"]) == key)
            evidence_sources = [
                source for source, meta in validated_sources
                if (meta["municipality"].casefold(), meta["uf"], meta["ibge_municipality_code"]) == key
            ]
            criteria.append({
                "concept": "municipality", "value": inferred, "field": "municipio",
                "status": "inferred_scope", "sources": evidence_sources,
                "definition": "Abrangência municipal identificada por metadados explícitos e validados contra limite oficial.",
                "caution": "A inferência depende da evidência oficial registrada, da versão do limite e da completude declarada; não representa cobertura nacional.",
            })

    # Aplica o escopo padrão somente depois de reconhecer ao menos um critério
    # útil. Perguntas genéricas continuam pedindo esclarecimento; critérios
    # reconhecidos sem localidade usam Campinas nesta versão do protótipo.
    # A inferência por cobertura validada acima tem precedência sobre o padrão.
    executable_filter_present = any(
        item["concept"] in {"property_area", "declared_app_presence"}
        for item in criteria
    )
    recognized_status_filter = any(
        item["concept"] == "declared_status" for item in criteria
    )
    vegetation_percentage_criterion = next(
        (
            item for item in unsupported
            if item.get("concept") == "native_vegetation_percentage"
        ),
        None,
    )
    blocked_environmental_search = vegetation_percentage_criterion is not None
    vegetation_operator_label = {
        "lt": "menor que",
        "lte": "no máximo",
        "gt": "maior que",
        "gte": "pelo menos",
    }.get(
        vegetation_percentage_criterion.get("operator", "lt")
        if vegetation_percentage_criterion else "lt",
        "com limite",
    )
    if (executable_filter_present or recognized_status_filter or blocked_environmental_search) and not any(item["concept"] == "municipality" for item in criteria) and not neighborhood_match:
        concept = concepts.get("municipality", {})
        criteria.append({
            "concept": "municipality",
            "value": "Campinas",
            "field": "municipio",
            "status": "default",
            "scope_resolution": "configured_prototype_default",
            "sources": concept.get("sources", []) if concept.get("available") else [{"dataset_id": "ibama_car_arcgis", "source": "IBAMA · CAR_NACIONAL · perímetros CAR"}],
            "definition": "Município padrão do protótipo, usado quando a pergunta não informa uma localidade.",
            "caution": "O escopo padrão é Campinas/SP nesta versão; não representa cobertura nacional.",
        })

    # Localidades menores não são confundidas com municípios. Sem polígono
    # oficial de bairro/distrito cadastrado, a consulta é bloqueada explicitamente.
    neighborhood = neighborhood_match
    if neighborhood:
        unsupported.append({
            "concept": "neighborhood_scope",
            "requested_value": district_names.get(neighborhood.group(1), neighborhood.group(1)),
            "unit": "",
            "reason": "A malha distrital IBGE disponível é uma referência estatística do Censo 2022 e não foi validada contra a legislação municipal vigente. O sistema reconhece a localidade, mas bloqueia o recorte de imóveis até essa validação territorial.",
        })

    return {
        "question": question,
        "mode": "deterministic_preview",
        "criteria": criteria,
        "unsupported_criteria": unsupported,
        "needs_clarification": not criteria and not unsupported,
        "executable": (
            bool(criteria)
            and not unsupported
            and any(item["concept"] == "municipality" for item in criteria)
            and all(item["concept"] in {"municipality", "declared_status", "property_area", "declared_app_presence"} for item in criteria)
            and (
                not any(item["concept"] == "declared_status" for item in criteria)
                or next((item.get("status") == "candidate" for item in criteria if item["concept"] == "municipality"), False)
            )
        ),
        "execution_status": "plan_ready" if criteria and not unsupported else "not_implemented",
        "message": (
            (
                f"A consulta por percentual de vegetação natural foi reconhecida, mas não foi executada. "
                f"O critério solicitado é {vegetation_operator_label} "
                f"{vegetation_percentage_criterion.get('requested_value', 'valor não informado')}%. "
                "Para classificar os imóveis, é necessário cruzar cada perímetro CAR com uma camada "
                "de cobertura e uso da terra de período definido, calcular a área de vegetação natural "
                "dentro do perímetro e dividir pela área geométrica do imóvel. A camada temática isolada "
                "ou a área declarada no CAR não permite obter esse percentual. Nenhuma contagem ou imóvel "
                "foi estimado."
            )
            if blocked_environmental_search else
            "A consulta identificou registros na camada temática APP do CAR e relaciona esses registros aos perímetros pelo código CAR. "
            "O resultado indica somente APP declarada; não certifica APP legal integral, validação ambiental ou regularidade."
            if app_match else
            "Município, área declarada e situação cadastral podem ser consultados no WFS público do SICAR/SP. "
            "A cobertura deste conector é estadual (São Paulo); critérios ambientais que dependem de cálculo ou cruzamento espacial permanecem bloqueados até validação do método."
        ),
        "catalog_available": catalog.get("available", False),
    }


@router.post("/interpret")
def interpret_search(request: InterpretRequest) -> dict[str, Any]:
    try:
        catalog = _catalog()
    except Exception as exc:
        # Não vazar DSN, credenciais ou detalhes internos da conexão.
        unavailable = {
            "question": request.question,
            "mode": "deterministic_preview",
            "criteria": [],
            "unsupported_criteria": [{
                "concept": "source_catalog",
                "requested_value": "unavailable",
                "reason": "O catálogo semântico está indisponível; as fontes não podem ser confirmadas para esta pergunta.",
            }],
            "needs_clarification": False,
            "executable": False,
            "execution_status": "catalog_unavailable",
            "message": f"Não foi possível consultar o catálogo semântico ({type(exc).__name__}).",
            "catalog_available": False,
        }
        return {**unavailable, "structured_plan": _structured_plan(unavailable, {"available": False, "source_registry": build_source_registry([])})}
    interpretation = interpret_question(request.question, catalog)
    return {**interpretation, "structured_plan": _structured_plan(interpretation, catalog)}



def _build_research_bi(
    profiles: list[dict[str, Any]],
    *,
    source_total: int | None,
    perimeter_returned: int,
    complete: bool,
    truncated: bool,
    source: str,
    source_errors: list[str] | None = None,
    area_calculation_applied: bool = False,
) -> dict[str, Any]:
    """Gera estatísticas no servidor e declara explicitamente o denominador."""
    status_counts: dict[str, int] = {}
    municipality_counts: dict[str, int] = {}
    for profile in profiles:
        status = str(profile.get("declared_status") or "Não informada")
        municipality = str(profile.get("municipio") or "Não informado")
        status_counts[status] = status_counts.get(status, 0) + 1
        municipality_counts[municipality] = municipality_counts.get(municipality, 0) + 1

    loaded = len(profiles)
    area_values = [
        float(profile["perimeter_area_ha"])
        for profile in profiles
        if profile.get("perimeter_area_ha") is not None
    ]
    area_bins = {
        "Até 10 ha": 0,
        "10–50 ha": 0,
        "50–100 ha": 0,
        "100–500 ha": 0,
        "Acima de 500 ha": 0,
    }
    for area_value in area_values:
        if area_value <= 10:
            area_bins["Até 10 ha"] += 1
        elif area_value <= 50:
            area_bins["10–50 ha"] += 1
        elif area_value <= 100:
            area_bins["50–100 ha"] += 1
        elif area_value <= 500:
            area_bins["100–500 ha"] += 1
        else:
            area_bins["Acima de 500 ha"] += 1
    return {
        "scope": "complete_result_set" if complete else "returned_subset",
        "source_total": source_total,
        "perimeter_returned": perimeter_returned,
        "profiles_count": loaded,
        "complete": complete,
        "truncated": truncated,
        "denominator": loaded,
        "denominator_label": "perfis com perímetro CAR efetivamente carregados",
        "source": source,
        "source_errors": source_errors or [],
        "status_distribution": [
            {"label": label, "count": count, "denominator": loaded}
            for label, count in sorted(status_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "municipality_distribution": [
            {"label": label, "count": count, "denominator": loaded}
            for label, count in sorted(municipality_counts.items(), key=lambda item: (-item[1], item[0]))
        ],
        "area": {
            "available": area_calculation_applied or any(profile.get("perimeter_area_ha") is not None for profile in profiles),
            "unit": "ha",
            "method": "união dos polígonos do perímetro CAR em EPSG:6933",
            "distribution": [
                {"label": label, "count": count, "denominator": len(area_values)}
                for label, count in area_bins.items() if count
            ],
            "measured_properties": len(area_values),
            "reason": (
                "Área geométrica calculada da geometria declarada; não equivale à área documental declarada no SICAR."
                if area_calculation_applied or any(profile.get("perimeter_area_ha") is not None for profile in profiles)
                else "A área geométrica só é calculada quando a consulta exige filtro por área e a fonte entrega todos os perímetros."
            ),
        },
        "notice": (
            "As distribuições descrevem somente os perfis efetivamente carregados. "
            + ("O conjunto retornado está completo conforme a contagem da fonte." if complete else "A fonte contém ou pode conter imóveis além dos carregados; não extrapole as distribuições para o universo total.")
            + ((" Foram registradas falhas em fontes consultadas: " + ", ".join(source_errors) + ". A completude final está indicada separadamente.") if source_errors else "")
        ),
    }

class AreaCalculationError(ValueError):
    """Falha de cálculo com diagnóstico seguro, sem expor código CAR ou geometria."""

    def __init__(self, reason_code: str, feature_index: int | None = None):
        self.reason_code = reason_code
        self.feature_index = feature_index
        super().__init__(reason_code)


class AreaCalculationStageError(RuntimeError):
    """Identifica a etapa interna que falhou sem reter dados da feição."""

    def __init__(self, stage: str, reason_code: str):
        self.stage = stage
        self.reason_code = reason_code
        super().__init__(reason_code)


def _polygon_coordinate_structure_reason(geometry: dict[str, Any]) -> str:
    """Classifica somente a estrutura, sem registrar posições ou identificadores."""
    kind = geometry.get("type")
    coords = geometry.get("coordinates")
    if kind not in {"Polygon", "MultiPolygon"}:
        return "unsupported_geometry_type"
    if not isinstance(coords, (list, tuple)):
        return "coordinates_not_array"
    if not coords:
        return "empty_coordinates"
    polygons = [coords] if kind == "Polygon" else coords
    for polygon in polygons:
        if not isinstance(polygon, (list, tuple)):
            return "polygon_not_array"
        if not polygon:
            return "empty_polygon_component"
        for ring in polygon:
            if not isinstance(ring, (list, tuple)):
                return "ring_not_array"
            if len(ring) < 4:
                return "ring_too_short"
            for position in ring:
                if not isinstance(position, (list, tuple)) or len(position) < 2:
                    return "position_not_xy_array"
                if any(
                    isinstance(v, bool) or not isinstance(v, (int, float))
                    or not __import__("math").isfinite(v)
                    for v in position[:2]
                ):
                    return "position_xy_not_finite_number"
            if list(ring[0][:2]) != list(ring[-1][:2]):
                return "ring_not_closed"
    return "geometry_library_rejected_coordinates"


def _normalize_polygon_coordinates_xy(geometry: dict[str, Any]) -> dict[str, Any]:
    """Normaliza posições GeoJSON poligonais para XY, mantendo anéis e partes."""
    if not isinstance(geometry, dict) or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        return geometry

    def xy(value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("Coordenadas poligonais inválidas.")
        # Preserva coordenadas vazias para que Shapely classifique a geometria.
        if not value:
            return value
        if isinstance(value[0], (int, float)) and not isinstance(value[0], bool):
            # GeoJSON pode trazer Z/M ou outras ordenadas adicionais.
            # Para área planimétrica, valide somente X e Y; ordenadas extras
            # não participam do cálculo e não devem invalidar a posição.
            if len(value) < 2 or any(
                not isinstance(number, (int, float)) or isinstance(number, bool)
                or not __import__("math").isfinite(number)
                for number in value[:2]
            ):
                raise ValueError("Posição GeoJSON inválida.")
            return [float(value[0]), float(value[1])]
        return [xy(child) for child in value]

    return {**geometry, "coordinates": xy(geometry.get("coordinates"))}


def _close_unclosed_polygon_rings(geometry: dict[str, Any]) -> dict[str, Any]:
    """Fecha anéis XY abertos sem alterar vértices; não inventa polígonos."""
    if geometry.get("type") not in {"Polygon", "MultiPolygon"}:
        return geometry
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, (list, tuple)):
        return geometry
    def close_ring(ring):
        if not isinstance(ring, (list, tuple)) or len(ring) < 3:
            return ring
        if any(not isinstance(p, (list, tuple)) or len(p) < 2 for p in ring):
            return ring
        if len({tuple(p[:2]) for p in ring}) < 3:
            return ring
        if list(ring[0][:2]) == list(ring[-1][:2]):
            return ring
        return [*ring, ring[0]]
    def close_polygon(polygon):
        if not isinstance(polygon, (list, tuple)):
            return polygon
        return [close_ring(ring) for ring in polygon]
    polygons = [coordinates] if geometry["type"] == "Polygon" else coordinates
    closed = [close_polygon(p) for p in polygons]
    return {**geometry, "coordinates": closed[0] if geometry["type"] == "Polygon" else closed}


def _remove_degenerate_zero_area_rings(geometry: dict[str, Any]) -> dict[str, Any]:
    """Remove apenas anéis comprovadamente sem área, preservando partes válidas.

    Um anel com menos de três posições XY distintas não delimita área. Em
    MultiPolygon, sua componente externa pode ser removida somente quando
    outras componentes válidas permanecem; em Polygon isolado, falha fechado.
    Anéis internos degenerados também não subtraem área e podem ser omitidos.
    Estruturas malformadas ou coordenadas não finitas não são descartadas.
    """
    if not isinstance(geometry, dict):
        return geometry
    kind = geometry.get("type")
    if kind not in {"Polygon", "MultiPolygon"}:
        return geometry

    def degenerate_ring(ring: Any) -> bool:
        if not isinstance(ring, (list, tuple)) or not ring:
            return False
        points = []
        for position in ring:
            if not isinstance(position, (list, tuple)) or len(position) < 2:
                return False
            xy = position[:2]
            if any(
                isinstance(value, bool) or not isinstance(value, (int, float))
                or not __import__("math").isfinite(value)
                for value in xy
            ):
                return False
            points.append((float(xy[0]), float(xy[1])))
        return len(set(points)) < 3

    def clean_polygon(polygon: Any) -> Any:
        if not isinstance(polygon, (list, tuple)) or not polygon:
            return polygon
        exterior = polygon[0]
        if degenerate_ring(exterior):
            return None
        return [exterior, *[
            ring for ring in polygon[1:] if not degenerate_ring(ring)
        ]]

    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, (list, tuple)) or not coordinates:
        return geometry
    if kind == "Polygon":
        cleaned = clean_polygon(coordinates)
        if cleaned is None:
            raise ValueError("Contorno externo sem área; geometria não pode ser medida.")
        return {**geometry, "coordinates": cleaned}

    cleaned_polygons = [
        cleaned for polygon in coordinates
        if (cleaned := clean_polygon(polygon)) is not None
    ]
    if not cleaned_polygons:
        raise ValueError("MultiPolygon contém somente componentes externas sem área.")
    return {**geometry, "coordinates": cleaned_polygons}


def _calculate_perimeter_area_ha(features: list[dict[str, Any]]) -> dict[str, float]:
    """Calcula a área em hectares pela união dos perímetros declarados em CRS equivalente."""
    try:
        transformer = Transformer.from_crs("EPSG:4326", "EPSG:6933", always_xy=True)
    except Exception as exc:
        raise AreaCalculationStageError("projection_setup", "projection_transformer_failed") from exc
    geometries_by_code: dict[str, list[Any]] = {}
    for feature_index, feature in enumerate(features):
        properties = feature.get("properties") or {}
        code = str(properties.get("cod_imovel") or "").strip()
        geometry = feature.get("geometry")
        if not code or not isinstance(geometry, dict):
            raise ValueError("Perímetro sem código CAR ou geometria válida para cálculo de área.")
        try:
            # Fechar anéis com três vértices distintos é uma reparação exata:
            # não acrescenta área. Nunca descartar uma casca inválida ou aceitar
            # coordenadas não finitas; falhar fechado nesses casos.
            geometry = _normalize_polygon_coordinates_xy(geometry)
            geometry = _close_unclosed_polygon_rings(geometry)
            geometry = _remove_degenerate_zero_area_rings(geometry)
            parsed = shape(geometry)
        except Exception as exc:
            raise AreaCalculationError("geometry_parse_failed", feature_index) from exc
        if parsed.is_empty:
            raise ValueError("Perímetro CAR contém geometria vazia ou inválida; área não calculada.")
        if not parsed.is_valid:
            try:
                parsed = make_valid(parsed)
            except Exception as exc:
                raise AreaCalculationStageError("geometry_repair", "geometry_repair_failed") from exc
        if parsed.is_empty or not parsed.is_valid:
            raise ValueError("Perímetro CAR continua inválido após reparo topológico.")
        geometries_by_code.setdefault(code, []).append(parsed)

    areas: dict[str, float] = {}
    for code, geometries in geometries_by_code.items():
        try:
            merged = unary_union(geometries)
        except Exception as exc:
            raise AreaCalculationStageError("geometry_union", "geometry_union_failed") from exc
        if merged.is_empty or not merged.is_valid:
            raise ValueError("A união dos perímetros CAR produziu geometria inválida.")
        try:
            projected = transform_geometry(transformer.transform, merged)
        except Exception as exc:
            raise AreaCalculationStageError("geometry_projection", "geometry_projection_failed") from exc
        try:
            area_ha = float(projected.area) / 10000.0
        except Exception as exc:
            raise AreaCalculationStageError("area_measurement", "geometry_area_measurement_failed") from exc
        if not area_ha > 0:
            raise ValueError("Área geométrica calculada não positiva.")
        areas[code] = area_ha
    return areas

def _recover_malformed_perimeter_geometry(feature: dict[str, Any], municipality: str, uf: str | None = None) -> tuple[dict[str, Any], str]:
    """Recupera uma geometria malformada do ArcGIS por código exato no SICAR WFS/SP."""
    properties = feature.get("properties") or {}
    code = str(properties.get("cod_imovel") or "").strip()
    if not code:
        error = ValueError("Não há código CAR para recuperação exata da geometria.")
        error.reason_code = "car_code_missing"
        raise error

    def validated_geometry(result: dict[str, Any]) -> dict[str, Any]:
        source_features = result.get("features") or []
        matches = [
            item for item in source_features
            if str((item.get("properties") or {}).get("cod_imovel") or "").strip() == code
            and isinstance(item.get("geometry"), dict)
        ]
        number_matched = result.get("number_matched")
        number_returned = result.get("number_returned", len(source_features))
        limit = result.get("limit")
        # A consulta usa limite 2 e código CAR exato. Se a API não fornecer a
        # contagem agregada, uma única feição retornada, sem paginação excedida,
        # ainda comprova unicidade dentro da resposta. Nunca aceitar 2 feições,
        # resultado parcial ou contagem maior que 1.
        count_unavailable_but_bounded = (
            number_matched is None and number_returned == 1
            and len(source_features) == 1 and limit is not None
            and int(limit) >= 2 and not result.get("has_more")
        )
        if (
            result.get("has_more")
            or len(source_features) != 1
            or number_returned != 1
            or len(matches) != 1
            or (number_matched != 1 and not count_unavailable_but_bounded)
        ):
            error = ValueError("A fonte não confirmou uma geometria única para o código CAR.")
            error.reason_code = "exact_match_not_unique"
            raise error
        geometry = matches[0]["geometry"]
        # Aplicar a mesma normalização usada no cálculo primário e na recuperação.
        try:
            geometry = _normalize_polygon_coordinates_xy(geometry)
            # A resposta exata pode repetir o anel aberto da fonte primária.
            # Fechar o último segmento preserva todos os vértices e evita
            # rejeitar a mesma geometria que o cálculo principal já normaliza.
            geometry = _close_unclosed_polygon_rings(geometry)
            geometry = _remove_degenerate_zero_area_rings(geometry)
            parsed = shape(geometry)
        except Exception as exc:
            error = ValueError("A geometria recuperada não pôde ser interpretada.")
            error.reason_code = "geometry_parse_failed"
            # Metadados estruturais sanitizados; nunca registrar CAR, coordenadas ou mensagem bruta.
            error.geometry_type = str(geometry.get("type") or "missing")[:40]
            error.coordinates_type = type(geometry.get("coordinates")).__name__
            error.parse_cause_type = type(exc).__name__
            error.parse_cause_reason = _polygon_coordinate_structure_reason(geometry)
            raise error from exc
        if parsed.geom_type not in {"Polygon", "MultiPolygon"}:
            error = ValueError("A geometria recuperada não equivale a uma geometria poligonal.")
            error.reason_code = "geometry_not_polygon"
            raise error
        if parsed.is_empty or not parsed.is_valid or parsed.area <= 0:
            error = ValueError("A geometria recuperada não passou na validação topológica.")
            error.reason_code = "geometry_topology_invalid"
            raise error
        return geometry

    # Primeiro reconsulta o mesmo registro público sem generalização, por código exato.
    # O adaptador descarta geometrias ausentes; a contagem independente impede aceitar
    # um subconjunto ou múltiplas feições como se fosse um único perímetro.
    try:
        primary = fetch_arcgis_property_perimeters(
            municipality, uf=(uf or properties.get("uf") or resolve_municipality_uf(municipality)),
            property_codes=[code], limit=2, timeout=20,
            return_geometry=True, include_count=True,
        )
        return validated_geometry(primary), "sicar_arcgis"
    except Exception as primary_error:
        # Registra somente classe e código de diagnóstico, nunca mensagem bruta.
        primary_error_type = type(primary_error).__name__
        primary_reason_code = getattr(
            primary_error,
            "reason_code",
            "primary_geometry_validation_failed" if isinstance(primary_error, ValueError) else "primary_source_failed",
        )
        primary_cause = primary_error.__cause__
        primary_cause_type = (
            type(primary_cause).__name__ if primary_cause is not None else None
        )
        primary_geometry_type = getattr(primary_error, "geometry_type", None)
        primary_coordinates_type = getattr(primary_error, "coordinates_type", None)
        primary_parse_cause_type = getattr(primary_error, "parse_cause_type", None)
        primary_parse_cause_reason = getattr(primary_error, "parse_cause_reason", None)
    try:
        fallback = fetch_wfs_property_perimeters(
            municipality, limit=2, timeout=20, property_codes=[code]
        )
        return validated_geometry(fallback), "sicar_wfs_sp"
    except Exception as fallback_error:
        # Erros de validação da resposta WFS preservam sua classificação; falhas
        # de transporte ficam encapsuladas sem mensagens ou URLs da fonte.
        fallback_reason_code = getattr(
            fallback_error,
            "reason_code",
            "fallback_geometry_validation_failed" if isinstance(fallback_error, ValueError) else "fallback_source_failed",
        )
        fallback_cause = fallback_error.__cause__
        fallback_cause_type = type(fallback_cause).__name__ if fallback_cause is not None else None
        transport_reason = getattr(fallback_cause, "reason", None)
        transport_reason_type = (
            type(transport_reason).__name__ if transport_reason is not None else None
        )
        transport_errno = getattr(transport_reason, "errno", None)
        safe_transport_errno = (
            transport_errno if isinstance(transport_errno, int) else None
        )
        diagnostic_attributes = {
            "primary_error_type": primary_error_type,
            "fallback_error_type": type(fallback_error).__name__,
            "primary_reason_code": primary_reason_code,
            "fallback_reason_code": fallback_reason_code,
            "primary_cause_type": primary_cause_type,
            "primary_geometry_type": primary_geometry_type,
            "primary_coordinates_type": primary_coordinates_type,
            "primary_parse_cause_type": primary_parse_cause_type,
            "primary_parse_cause_reason": primary_parse_cause_reason,
            "fallback_cause_type": fallback_cause_type,
            "fallback_transport_reason_type": transport_reason_type,
            "fallback_transport_errno": safe_transport_errno,
        }
        if isinstance(fallback_error, ValueError):
            for attribute, value in diagnostic_attributes.items():
                if value is not None:
                    setattr(fallback_error, attribute, value)
            raise
        error = RuntimeError("As fontes primária e secundária falharam na recuperação exata da geometria.")
        for attribute, value in diagnostic_attributes.items():
            if value is not None:
                setattr(error, attribute, value)
        raise error from fallback_error


def _aggregate_property_profiles(features: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Agrupa perímetros e evidências temáticas pelo código CAR."""
    profiles: dict[str, dict[str, Any]] = {}
    for feature in features:
        props = feature.get("properties") or {}
        code = str(props.get("cod_imovel") or "").strip()
        if not code:
            continue
        profile = profiles.setdefault(code, {"cod_imovel": code, "municipio": props.get("municipio"), "uf": props.get("uf"), "tipo_imovel": props.get("tipo_imovel"), "themes": [], "sources": [], "thematic_feature_count": 0, "perimeter_available": False, "declared_area_ha": None, "perimeter_area_ha": None, "declared_status": None})
        source = props.get("source_file") or props.get("dataset_id")
        if source and source not in profile["sources"]:
            profile["sources"].append(source)
        if props.get("feature_kind") == "property_perimeter":
            profile["perimeter_available"] = True
            profile["declared_area_ha"] = props.get("declared_area_ha")
            profile["perimeter_area_ha"] = props.get("perimeter_area_ha")
            profile["declared_status"] = props.get("status_imovel")
            profile["uf"] = props.get("uf") or profile["uf"]
            profile["tipo_imovel"] = props.get("tipo_imovel") or profile["tipo_imovel"]
        elif props.get("feature_kind") == "thematic_summary":
            profile["thematic_feature_count"] += int(props.get("thematic_feature_count") or 0)
            for theme in props.get("themes") or []:
                if theme and theme not in profile["themes"]:
                    profile["themes"].append(theme)
        else:
            profile["thematic_feature_count"] += 1
            theme = props.get("theme") or props.get("dataset_id")
            if theme and theme not in profile["themes"]:
                profile["themes"].append(theme)
    return profiles
@router.post("/property-perimeters/viewport")
def property_perimeters_viewport(request: PropertyPerimeterViewportRequest) -> dict[str, Any]:
    """Carrega somente perímetros que intersectam a área visível do mapa."""
    min_lon, min_lat, max_lon, max_lat = request.bbox
    if (not all(__import__("math").isfinite(value) for value in request.bbox)
            or not -180 <= min_lon < max_lon <= 180 or not -90 <= min_lat < max_lat <= 90):
        raise HTTPException(status_code=422, detail="A área visível do mapa é inválida.")
    if len(set(request.property_codes)) != len(request.property_codes) or any(
        not code.strip() or len(code) > 128 or any(ord(char) < 32 for char in code)
        for code in request.property_codes
    ):
        raise HTTPException(status_code=422, detail="A lista de códigos CAR contém valores inválidos ou repetidos.")
    try:
        uf = resolve_municipality_uf(request.municipality)
        tolerance = min(0.0015, max(0.000005, 360 / (256 * (2 ** request.zoom)) * 0.2))
        result = fetch_arcgis_property_perimeters(
            request.municipality, uf=uf, property_codes=request.property_codes,
            bbox=request.bbox, limit=request.limit, offset=0, timeout=20,
            return_geometry=True, include_count=False,
            generalization_tolerance=tolerance,
        )
        return {
            "type": "FeatureCollection",
            "features": result.get("features") or [],
            "municipality": request.municipality,
            "bbox": list(request.bbox),
            "returned_count": result.get("number_returned", 0),
            "limit": request.limit,
            "zoom": request.zoom,
            "geometry_generalization": {"method": "ArcGIS maxAllowableOffset", "tolerance_degrees": tolerance, "display_only": True},
            "has_more": result.get("has_more", False),
            "crs": "EPSG:4326",
            "source": result.get("source"),
            "notice": "Somente perímetros CAR que intersectam a área visível foram carregados. Os limites são declaratórios.",
        }
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Não foi possível carregar os perímetros da área visível ({type(exc).__name__}).") from exc


@router.get("/source-health")
def source_health(municipality: str = "Campinas") -> dict[str, Any]:
    """Diagnostica a fonte primária e o fallback público elegível sem expor códigos CAR."""
    name = municipality.strip()
    if not 2 <= len(name) <= 80 or any(ord(char) < 32 for char in name):
        return {"status": "invalid_request", "message": "Informe um município válido."}
    try:
        uf = resolve_municipality_uf(name)
    except Exception as exc:
        return {
            "status": "unavailable",
            "source": "IBGE geocoding",
            "municipality_tested": name,
            "error_type": type(exc).__name__,
            "message": "Não foi possível resolver o município. Nenhum dado de imóvel foi retornado.",
        }

    primary_error: Exception | None = None
    try:
        result = fetch_arcgis_property_perimeters(
            name, uf=uf, limit=1, offset=0, timeout=SOURCE_HEALTH_TIMEOUT_SECONDS
        )
        sample = (result.get("features") or [None])[0]
        if sample and sample.get("geometry"):
            properties = sample.get("properties") or {}
            return {
                "status": "available",
                "source": result.get("source"),
                "layer": result.get("layer"),
                "municipality_tested": name,
                "uf_tested": uf,
                "timeout_seconds": SOURCE_HEALTH_TIMEOUT_SECONDS,
                "matched_count": result.get("number_matched"),
                "sample_count": result.get("number_returned", 0),
                "geometry_type": sample["geometry"].get("type"),
                "required_attributes_present": all(
                    properties.get(key) is not None for key in ("cod_imovel", "municipio", "uf")
                ),
                "crs": result.get("crs"),
                "fallback_used": False,
                "notice": "Diagnóstico de disponibilidade; não representa uma pesquisa completa nem valida os atributos declaratórios.",
            }
        primary_error = RuntimeError("Fonte primária sem feição geométrica para o município.")
    except Exception as exc:
        primary_error = exc

    # O WFS do SICAR é o fallback de perímetros somente para municípios paulistas.
    if uf == "SP":
        try:
            fallback = fetch_wfs_property_perimeters(
                name, limit=1, offset=0, timeout=SOURCE_HEALTH_TIMEOUT_SECONDS
            )
            sample = (fallback.get("features") or [None])[0]
            if sample and sample.get("geometry"):
                properties = sample.get("properties") or {}
                return {
                    "status": "available",
                    "source": fallback.get("source"),
                    "layer": fallback.get("layer"),
                    "municipality_tested": name,
                    "uf_tested": uf,
                    "timeout_seconds": SOURCE_HEALTH_TIMEOUT_SECONDS,
                    "matched_count": fallback.get("number_matched"),
                    "sample_count": fallback.get("number_returned", 0),
                    "geometry_type": sample["geometry"].get("type"),
                    "required_attributes_present": all(
                        properties.get(key) is not None for key in ("cod_imovel", "municipio", "uf")
                    ),
                    "crs": fallback.get("crs"),
                    "fallback_used": True,
                    "primary_source_error_type": type(primary_error).__name__,
                    "notice": "Fonte primária indisponível; diagnóstico atendido pelo fallback SICAR WFS. Não representa pesquisa completa nem valida atributos declaratórios.",
                }
            fallback_error = RuntimeError("Fallback SICAR WFS sem feição geométrica para o município.")
        except Exception as exc:
            fallback_error = exc
    else:
        fallback_error = None

    return {
        "status": "unavailable",
        "source": "IBAMA ArcGIS REST" if fallback_error is None else "IBAMA ArcGIS REST + SICAR WFS",
        "municipality_tested": name,
        "uf_tested": uf,
        "primary_error_type": type(primary_error).__name__,
        "fallback_error_type": type(fallback_error).__name__ if fallback_error else None,
        "message": "As fontes públicas de perímetros não responderam à consulta diagnóstica. Nenhum dado de imóvel foi retornado.",
    }


@router.get("/property-themes")
def property_themes(cod_imovel: str, limit: int = 100, offset: int = 0) -> dict[str, Any]:
    """Carrega geometrias temáticas APP sob demanda para um código CAR selecionado."""
    code = str(cod_imovel or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9.-]{8,80}", code):
        raise HTTPException(status_code=400, detail="Código CAR inválido.")
    if not 1 <= limit <= 200 or offset < 0 or offset > 10000:
        raise HTTPException(status_code=400, detail="Paginação de feições temáticas inválida.")
    if not dsn_configured():
        raise HTTPException(status_code=503, detail="Catálogo geográfico indisponível.")
    try:
        with connect() as conn:
            rows = conn.execute("SELECT metadata FROM car_datasets ORDER BY dataset_id").fetchall()
        datasets = [row[0] for row in rows]
        registry = build_source_registry(datasets)
        app_ids = {
            item["source_id"] for item in registry.get("registered_datasets", [])
            if "app" in (item.get("themes") or [])
            and item.get("has_geometry")
            and {"cod_imovel", "municipio"}.issubset(set(item.get("fields") or []))
        }
        features: list[dict[str, Any]] = []
        source_total = 0
        source_rows_returned = 0
        source_ids: list[str] = []
        for meta in datasets:
            dataset_id = str(meta.get("dataset_id") or "")
            if dataset_id not in app_ids:
                continue
            result = query_features(
                dataset_id,
                filters={"cod_imovel": code},
                limit=limit,
                offset=offset,
                include_geometry=True,
                target_srid=4326,
            )
            source_total += int(result.get("total") or 0)
            source_rows_returned += len(result.get("records") or [])
            source_ids.append(dataset_id)
            for record in result.get("records") or []:
                props = record.get("properties") or {}
                geometry = record.get("geometry")
                if geometry is None:
                    continue
                features.append({
                    "type": "Feature",
                    "geometry": geometry,
                    "properties": {
                        "cod_imovel": code,
                        "municipio": props.get("municipio"),
                        "theme": props.get("nom_tema"),
                        "declared_theme_area_ha": props.get("num_area"),
                        "declared_theme_condition": props.get("des_condic"),
                        "declared_theme_status": props.get("ind_status"),
                        "source_file": meta.get("file_name"),
                        "dataset_id": dataset_id,
                        "feature_kind": "thematic",
                    },
                })
        if not source_ids:
            raise HTTPException(status_code=404, detail="Camada pública de APP não encontrada no catálogo.")
        return {
            "type": "FeatureCollection",
            "features": features,
            "cod_imovel": code,
            "source_dataset_ids": source_ids,
            "source_total": source_total,
            "returned_count": len(features),
            "limit": limit,
            "offset": offset,
            "has_more": offset + source_rows_returned < source_total,
            "crs": "EPSG:4326",
            "notice": "Feições declaradas na camada APP do CAR. A geometria e os atributos não certificam regularidade ambiental.",
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Não foi possível carregar as feições temáticas ({type(exc).__name__}).") from exc


@router.post("/execute")
def execute_search(request: InterpretRequest) -> dict[str, Any]:
    """Cruza perímetros declarados do SICAR com evidências temáticas do PostGIS."""
    try:
        catalog = _catalog()
        plan = interpret_question(request.question, catalog)
        plan["structured_plan"] = _structured_plan(plan, catalog)
        if not catalog.get("available"):
            return {**plan, "execution_status": "catalog_unavailable", "results": None}
        if plan["unsupported_criteria"]:
            return {
                **plan,
                "execution_status": "blocked_by_unavailable_criteria",
                "results": None,
                "message": "A pesquisa não foi executada porque há critérios que não podem ser avaliados com segurança.",
            }
        if not plan["executable"]:
            return {
                **plan,
                "execution_status": "needs_clarification",
                "results": None,
                "message": "Informe um critério reconhecido para executar a pesquisa. Sem localidade informada, o sistema usa Campinas/SP como escopo padrão quando aplicável.",
            }

        filters: dict[str, Any] = {}
        for criterion in plan["criteria"]:
            if criterion["concept"] == "municipality":
                filters["municipio"] = {"$ilike": criterion["value"]}
            elif criterion["concept"] in {"declared_status", "declared_app_presence", "property_area"}:
                continue
            else:
                return {
                    **plan,
                    "execution_status": "unsupported_filter",
                    "results": None,
                    "message": "Um dos filtros reconhecidos ainda não possui executor validado.",
                }

        with connect() as conn:
            rows = conn.execute(
                "SELECT metadata FROM car_datasets ORDER BY dataset_id"
            ).fetchall()
        datasets = [row[0] for row in rows]
        execution_catalog = {
            **catalog,
            "source_registry": build_source_registry(datasets),
        }
        plan["structured_plan"] = _structured_plan(plan, execution_catalog)
        source_selection = plan["structured_plan"]["source_selection"]
        enrichment_ids = {
            item["source_id"] for item in source_selection.get("enrichment_sources", [])
        }
        app_filter_source_ids = {
            item["source_id"]
            for item in source_selection.get("enrichment_sources", [])
            if item.get("role") == "declared_theme_filter"
        }
        app_filter_requested = any(
            item.get("concept") == "declared_app_presence"
            for item in plan["criteria"]
        )
        eligible = [
            meta for meta in datasets
            if str(meta.get("dataset_id") or "") in enrichment_ids
            and meta.get("geometry_column")
            and all(
                field in {column.get("name") for column in (meta.get("columns") or [])}
                for field in ("cod_imovel", "municipio", *filters.keys())
            )
        ]
        features: list[dict[str, Any]] = []
        profile_thematic_features: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []
        total_records = 0
        thematic_rows_fetched = 0
        thematic_page_size = 500
        max_thematic_rows = 10000
        thematic_source_stats: list[dict[str, Any]] = []
        executed_enrichment_sources: list[str] = []
        for meta in eligible:
            dataset_id = str(meta["dataset_id"])
            source_stats: dict[str, Any] = {
                "dataset_id": dataset_id,
                "source_total": None,
                "rows_fetched": 0,
                "geometries_returned": 0,
                "complete": False,
                "truncated": False,
                "status": "pending",
                "geometry_deferred": dataset_id in app_filter_source_ids,
            }
            if dataset_id in app_filter_source_ids:
                try:
                    index = query_app_theme_index(
                        dataset_id,
                        filters["municipio"]["$ilike"],
                        max_codes=10000,
                    )
                    source_stats["source_total"] = index["total_rows"]
                    source_stats["rows_fetched"] = index["total_rows"]
                    source_stats["distinct_car_codes"] = index["distinct_codes"]
                    source_stats["complete"] = index["complete"]
                    source_stats["truncated"] = index["truncated"]
                    source_stats["status"] = "complete" if index["complete"] else "truncated"
                    source_stats["aggregation_mode"] = "server_grouped_by_car_code"
                    total_records += index["total_rows"]
                    thematic_rows_fetched += index["total_rows"]
                    for item in index["profiles"]:
                        profile_thematic_features.append({
                            "type": "Feature",
                            "geometry": None,
                            "properties": {
                                "cod_imovel": item["cod_imovel"],
                                "municipio": item["municipio"],
                                "dataset_id": dataset_id,
                                "source_file": meta.get("file_name"),
                                "feature_kind": "thematic_summary",
                                "thematic_feature_count": item["feature_count"],
                                "themes": item["themes"],
                            },
                        })
                    if dataset_id not in executed_enrichment_sources:
                        executed_enrichment_sources.append(dataset_id)
                except Exception as exc:
                    source_stats["status"] = "error"
                    source_stats["error"] = type(exc).__name__
                    errors.append({
                        "dataset_id": dataset_id,
                        "error": type(exc).__name__,
                        "records_fetched": 0,
                        "source_total": None,
                    })
                thematic_source_stats.append(source_stats)
                continue

            offset = 0
            try:
                while True:
                    remaining = max_thematic_rows - thematic_rows_fetched
                    if remaining <= 0:
                        source_stats["status"] = (
                            "truncated" if offset > 0 else "not_queried_global_limit"
                        )
                        source_stats["truncated"] = True
                        break
                    page_limit = min(thematic_page_size, remaining)
                    result = query_features(
                        dataset_id,
                        filters=filters,
                        limit=page_limit,
                        offset=offset,
                        include_geometry=dataset_id not in app_filter_source_ids,
                        target_srid=int(meta["srs_id"]) if meta.get("srs_id") else None,
                    )
                    if dataset_id not in executed_enrichment_sources:
                        executed_enrichment_sources.append(dataset_id)
                    if source_stats["source_total"] is None and result.get("total") is not None:
                        source_stats["source_total"] = int(result["total"])
                        total_records += source_stats["source_total"]
                    records = result.get("records") or []
                    rows_returned = len(records)
                    source_stats["rows_fetched"] += rows_returned
                    thematic_rows_fetched += rows_returned
                    for record in records:
                        geometry = record.get("geometry")
                        props = record.get("properties") or {}
                        thematic_feature = {
                            "type": "Feature",
                            "geometry": geometry,
                            "properties": {
                                "cod_imovel": props.get("cod_imovel"),
                                "municipio": props.get("municipio"),
                                "dataset_id": dataset_id,
                                "source_file": meta.get("file_name"),
                                "feature_kind": "thematic",
                                "theme": props.get("nom_tema"),
                                "declared_theme_area_ha": props.get("num_area"),
                                "declared_theme_condition": props.get("des_condic"),
                                "declared_theme_status": props.get("ind_status"),
                            },
                        }
                        if dataset_id in app_filter_source_ids:
                            profile_thematic_features.append(thematic_feature)
                            continue
                        if geometry is None:
                            continue
                        features.append(thematic_feature)
                        source_stats["geometries_returned"] += 1
                    offset += rows_returned

                    source_total = source_stats["source_total"]
                    if source_total is not None and offset >= source_total:
                        source_stats["complete"] = True
                        source_stats["status"] = "complete"
                        break
                    if rows_returned == 0:
                        if source_total == 0 and offset == 0:
                            source_stats["complete"] = True
                            source_stats["status"] = "complete"
                        else:
                            source_stats["status"] = "incomplete_empty_page"
                        break
                    if rows_returned < page_limit:
                        source_stats["status"] = (
                            "incomplete_unknown_total"
                            if source_total is None else "incomplete_short_page"
                        )
                        break
                    if thematic_rows_fetched >= max_thematic_rows:
                        source_stats["status"] = "truncated"
                        source_stats["truncated"] = True
                        break
            except Exception as exc:
                source_stats["status"] = "error"
                source_stats["error"] = type(exc).__name__
                errors.append({
                    "dataset_id": dataset_id,
                    "error": type(exc).__name__,
                    "records_fetched": source_stats["rows_fetched"],
                    "source_total": source_stats["source_total"],
                })
            thematic_source_stats.append(source_stats)

        thematic_features = features
        app_filter_source_stats = [
            item for item in thematic_source_stats
            if item.get("dataset_id") in app_filter_source_ids
        ]
        if app_filter_requested and (
            not app_filter_source_stats
            or any(not item.get("complete") or item.get("status") != "complete" for item in app_filter_source_stats)
        ):
            return {
                **plan,
                "execution_status": "app_declaration_source_incomplete",
                "results": None,
                "message": (
                    "A camada de APP declarada não foi consultada integralmente. "
                    "A pesquisa foi interrompida para não classificar imóveis como sem APP por ausência de dados."
                ),
                "thematic_source_stats": thematic_source_stats,
                "source_errors": errors,
            }
        app_declared_codes = {
            str((feature.get("properties") or {}).get("cod_imovel") or "").strip()
            for feature in profile_thematic_features
            if (feature.get("properties") or {}).get("dataset_id") in app_filter_source_ids
            and str((feature.get("properties") or {}).get("cod_imovel") or "").strip()
        }
        municipality = next((item["value"] for item in plan["criteria"] if item["concept"] == "municipality"), None)
        status_code = next((item["value"] for item in plan["criteria"] if item["concept"] == "declared_status"), None)
        area_criterion = next((item for item in plan["criteria"] if item["concept"] == "property_area"), None)
        perimeter_result = None
        perimeter_errors: list[str] = []
        page_size = 2000
        max_perimeters = 10000
        perimeter_features: list[dict[str, Any]] = []
        source_total: int | None = None
        perimeter_source = None
        source_has_more = False
        municipality_uf = None
        selected_primary_ids = {
            item["source_id"] for item in source_selection.get("primary_sources", [])
        }
        selected_fallback_ids = {
            item["source_id"] for item in source_selection.get("fallback_sources", [])
        }
        attempted_sources: list[str] = []
        executed_sources: list[str] = []
        failed_sources: list[dict[str, str]] = []
        source_selection["execution_started"] = False
        source_selection["attempted_sources"] = attempted_sources
        source_selection["executed_sources"] = executed_sources
        source_selection["failed_sources"] = failed_sources
        source_selection["executed_enrichment_sources"] = executed_enrichment_sources
        try:
            if app_filter_requested and not app_declared_codes:
                # A camada APP foi consultada integralmente e não contém códigos CAR.
                # Não há motivo para baixar todos os perímetros do município.
                perimeter_source = "IBAMA · CAR_NACIONAL · perímetros (filtro APP vazio; consulta dispensada)"
                source_total = 0
            else:
                municipality_uf = resolve_municipality_uf(municipality)
                if "ibama_car_arcgis" not in selected_primary_ids:
                    raise RuntimeError("Nenhuma fonte primária de perímetros compatível foi selecionada.")
                source_selection["execution_started"] = True
                attempted_sources.append("ibama_car_arcgis")
            if app_filter_requested:
                # ArcGIS/enterprise geodatabases may reject very large SQL IN
                # clauses. Query APP-linked CAR identifiers in bounded batches
                # and preserve the complete count across all batches.
                app_codes = sorted(app_declared_codes)
                app_source_total = 0
                app_source_total_known = True
                for code_start in range(0, len(app_codes), 500):
                    code_batch = app_codes[code_start:code_start + 500]
                    offset = 0
                    chunk_total = None
                    while offset < max_perimeters:
                        perimeter_query = {
                            "uf": municipality_uf, "status": status_code,
                            "limit": page_size, "offset": offset, "timeout": 20,
                            "return_geometry": area_criterion is not None,
                            "property_codes": code_batch,
                        }
                        page = fetch_arcgis_property_perimeters(municipality, **perimeter_query)
                        if "ibama_car_arcgis" not in executed_sources:
                            executed_sources.append("ibama_car_arcgis")
                        if perimeter_source is None:
                            perimeter_source = page.get("source")
                        if chunk_total is None:
                            chunk_total = page.get("number_matched")
                        batch = page.get("features") or []
                        perimeter_features.extend(batch)
                        offset += len(batch)
                        if not page.get("has_more"):
                            break
                        if len(perimeter_features) >= max_perimeters:
                            source_has_more = True
                            break
                        if not batch:
                            source_has_more = True
                            break
                    if chunk_total is None:
                        app_source_total_known = False
                    else:
                        app_source_total += int(chunk_total)
                    if source_has_more:
                        break
                source_total = app_source_total if app_source_total_known else None
            else:
                offset = 0
                while offset < max_perimeters:
                    perimeter_query = {
                        "uf": municipality_uf, "status": status_code,
                        "limit": page_size, "offset": offset, "timeout": 20,
                        "return_geometry": area_criterion is not None,
                    }
                    page = fetch_arcgis_property_perimeters(municipality, **perimeter_query)
                    if "ibama_car_arcgis" not in executed_sources:
                        executed_sources.append("ibama_car_arcgis")
                    if perimeter_source is None:
                        perimeter_source = page.get("source")
                        source_total = page.get("number_matched")
                    batch = page.get("features") or []
                    perimeter_features.extend(batch)
                    if not batch:
                        break
                    offset += len(batch)
                    source_has_more = bool(page.get("has_more"))
                    if not source_has_more:
                        break
                    if len(perimeter_features) >= max_perimeters:
                        break
        except Exception as exc:
            perimeter_errors.append(type(exc).__name__)
            if attempted_sources and attempted_sources[-1] == "ibama_car_arcgis":
                failed_sources.append({"source_id": "ibama_car_arcgis", "error": type(exc).__name__})

        # SICAR WFS permanece como fallback legado apenas para SP. A resposta
        # também é paginada; não se mistura uma página parcial de uma
        # fonte com outra fonte sem preservar a proveniência.
        if not perimeter_features and source_total != 0 and municipality_uf == "SP" and "sicar_wfs_sp" in selected_fallback_ids:
            # O fallback passa a ser a fonte efetiva da resposta. Não preserve
            # contagem/fonte de uma consulta primária vazia como se descrevesse
            # as geometrias que vierem do WFS.
            perimeter_source = None
            source_total = None
            source_has_more = False
            try:
                wfs_offset = 0
                wfs_page_size = 100
                while wfs_offset < max_perimeters:
                    if "sicar_wfs_sp" not in selected_fallback_ids:
                        break
                    if "sicar_wfs_sp" not in attempted_sources:
                        attempted_sources.append("sicar_wfs_sp")
                        source_selection["execution_started"] = True
                    perimeter_result = fetch_wfs_property_perimeters(
                        municipality, status=status_code,
                        limit=wfs_page_size, offset=wfs_offset,
                    )
                    if "sicar_wfs_sp" not in executed_sources:
                        executed_sources.append("sicar_wfs_sp")
                    if perimeter_source is None:
                        perimeter_source = perimeter_result.get("source")
                        source_total = perimeter_result.get("number_matched")
                    batch = perimeter_result.get("features") or []
                    perimeter_features.extend(batch)
                    if not batch:
                        break
                    wfs_offset += len(batch)
                    source_has_more = (
                        wfs_offset < source_total if source_total is not None
                        else len(batch) == wfs_page_size
                    )
                    if not source_has_more or len(perimeter_features) >= max_perimeters:
                        break
            except Exception as exc:
                perimeter_errors.append("SICAR WFS: " + type(exc).__name__)
                if "sicar_wfs_sp" in attempted_sources:
                    failed_sources.append({"source_id": "sicar_wfs_sp", "error": type(exc).__name__})

        source_selection["attempted_sources"] = attempted_sources
        source_selection["executed_sources"] = executed_sources
        source_selection["failed_sources"] = failed_sources
        source_selection["executed_enrichment_sources"] = executed_enrichment_sources

        if not perimeter_features and source_total != 0:
            return {
                **plan,
                "execution_status": "perimeter_source_unavailable",
                "results": None,
                "message": "Não foi possível obter os perímetros CAR nas fontes públicas consultadas. Nenhum imóvel foi apresentado como resultado.",
                "source_errors": perimeter_errors,
                "map_notice": "Pesquisa não concluída: feições temáticas isoladas não permitem identificar com segurança os imóveis correspondentes.",
            }

        raw_perimeter_returned_count = len(perimeter_features)
        raw_perimeter_source_total = source_total
        raw_perimeter_codes = {
            str((feature.get("properties") or {}).get("cod_imovel") or "").strip()
            for feature in perimeter_features
            if str((feature.get("properties") or {}).get("cod_imovel") or "").strip()
        }
        raw_perimeter_records_with_code = sum(
            1 for feature in perimeter_features
            if str((feature.get("properties") or {}).get("cod_imovel") or "").strip()
        )
        raw_perimeter_records_without_code = len(perimeter_features) - raw_perimeter_records_with_code
        raw_perimeter_extra_features = raw_perimeter_records_with_code - len(raw_perimeter_codes)
        raw_perimeter_complete = (
            raw_perimeter_source_total is not None
            and raw_perimeter_returned_count >= raw_perimeter_source_total
            and not source_has_more
        )

        if area_criterion is not None:
            if not raw_perimeter_complete or raw_perimeter_records_without_code > 0:
                return {
                    **plan,
                    "execution_status": "area_filter_incomplete_source",
                    "results": None,
                    "message": (
                        "O filtro por área geométrica exige todos os perímetros e um código CAR identificável em cada feição. "
                        "A fonte não confirmou a completude do conjunto ou retornou feições sem código CAR; nenhum resultado parcial será apresentado como completo."
                    ),
                    "property_perimeter_total_matched": raw_perimeter_source_total,
                    "property_perimeter_returned_count": raw_perimeter_returned_count,
                    "perimeter_source": perimeter_source,
                }
            recovered_geometry_count = 0
            recovered_feature_indexes: set[int] = set()
            calculation_stage = "geometry_calculation"
            try:
                while True:
                    try:
                        calculation_stage = "geometry_calculation"
                        areas_by_code = _calculate_perimeter_area_ha(perimeter_features)
                        break
                    except AreaCalculationError as exc:
                        index = exc.feature_index
                        if (exc.reason_code != "geometry_parse_failed" or index is None
                                or not 0 <= index < len(perimeter_features)
                                or index in recovered_feature_indexes):
                            raise
                        recovered_feature_indexes.add(index)
                        calculation_stage = "geometry_recovery"
                        recovered_geometry, recovery_source = _recover_malformed_perimeter_geometry(
                            perimeter_features[index], municipality, uf=municipality_uf
                        )
                        perimeter_features[index]["geometry"] = recovered_geometry
                        perimeter_features[index].setdefault("properties", {})["geometry_source_fallback"] = recovery_source
                        recovered_geometry_count += 1
            except AreaCalculationError as exc:
                return {
                    **plan,
                    "execution_status": "area_calculation_failed",
                    "results": None,
                    "message": "A fonte pública retornou uma geometria que não pôde ser interpretada ou recuperada; nenhum resultado parcial foi apresentado.",
                    "area_calculation_diagnostic": {
                        "reason_code": exc.reason_code,
                        "feature_index": exc.feature_index,
                        "feature_count": len(perimeter_features),
                    },
                }
            except Exception as exc:
                return {
                    **plan,
                    "execution_status": "area_calculation_failed",
                    "results": None,
                    "message": f"Não foi possível calcular a área geométrica de todos os perímetros ({type(exc).__name__}).",
                    "area_calculation_diagnostic": _safe_area_recovery_diagnostic(
                        exc, calculation_stage
                    ),
                }
            for feature in perimeter_features:
                props = feature.setdefault("properties", {})
                props["perimeter_area_ha"] = areas_by_code.get(str(props.get("cod_imovel") or "").strip())
            operator = area_criterion["operator"]
            if operator == "within":
                bounds = area_criterion.get("value") or {}
                lower = float(bounds.get("minimum", 0))
                upper = float(bounds.get("maximum", 0))
                if lower <= 0 or upper <= 0 or lower > upper:
                    return {
                        **plan,
                        "execution_status": "invalid_area_range",
                        "results": None,
                        "message": "O intervalo de área é inválido; nenhum resultado foi apresentado.",
                    }
                compare = lambda value: lower <= value <= upper
            else:
                threshold = float(area_criterion["value"])
                comparisons = {
                    "gt": lambda value: value > threshold,
                    "gte": lambda value: value >= threshold,
                    "lt": lambda value: value < threshold,
                    "lte": lambda value: value <= threshold,
                }
                compare = comparisons.get(operator)
            if compare is None:
                return {
                    **plan,
                    "execution_status": "unsupported_area_operator",
                    "results": None,
                    "message": "O operador de comparação de área não possui executor validado.",
                }
            perimeter_features = [
                feature for feature in perimeter_features
                if feature["properties"].get("perimeter_area_ha") is not None
                and compare(float(feature["properties"]["perimeter_area_ha"]))
            ]

        if app_filter_requested:
            perimeter_features = [
                feature for feature in perimeter_features
                if str((feature.get("properties") or {}).get("cod_imovel") or "").strip() in app_declared_codes
            ]
        perimeter_codes = {
            str((feature.get("properties") or {}).get("cod_imovel") or "").strip()
            for feature in perimeter_features
            if str((feature.get("properties") or {}).get("cod_imovel") or "").strip()
        }
        thematic_features = [
            feature for feature in thematic_features
            if str((feature.get("properties") or {}).get("cod_imovel") or "").strip() in perimeter_codes
        ]
        profile_thematic_features = [
            feature for feature in profile_thematic_features
            if str((feature.get("properties") or {}).get("cod_imovel") or "").strip() in perimeter_codes
        ]
        # Os atributos dos perímetros bastam para perfis e BI. As geometrias
        # são entregues separadamente, sob demanda, por extensão visível do mapa.
        features = thematic_features
        profiles = sorted(
            _aggregate_property_profiles(perimeter_features + features + profile_thematic_features).values(),
            key=lambda item: item["cod_imovel"],
        )
        perimeter_returned = len(perimeter_features)
        thematic_complete = (
            all(item["complete"] for item in thematic_source_stats)
            if thematic_source_stats else None
        )
        # A contagem de feições da fonte não equivale à contagem de imóveis:
        # cada perímetro precisa ter código CAR para entrar nos perfis e no BI.
        # Se houver feição sem identificador, o universo de imóveis consolidados
        # não pode ser declarado completo, mesmo quando a paginação terminou.
        property_identity_complete = raw_perimeter_records_without_code == 0
        perimeter_complete = (
            raw_perimeter_complete
            and property_identity_complete
            and (not app_filter_requested or all(item.get("complete") for item in app_filter_source_stats))
        )
        perimeter_truncated = raw_perimeter_returned_count >= max_perimeters and source_has_more and (raw_perimeter_source_total is None or raw_perimeter_returned_count < raw_perimeter_source_total)
        bi_source_total = perimeter_returned if app_filter_requested else raw_perimeter_source_total
        bi_source_name = (
            (perimeter_source or "Fonte CAR") + " + APP declarada no CAR"
            if app_filter_requested else perimeter_source or "Fonte não identificada"
        )
        bi = _build_research_bi(
            profiles, source_total=bi_source_total, perimeter_returned=perimeter_returned,
            complete=perimeter_complete, truncated=perimeter_truncated,
            source=bi_source_name,
            source_errors=perimeter_errors,
            area_calculation_applied=area_criterion is not None,
        )
        thematic_truncated = any(item["truncated"] for item in thematic_source_stats)
        return {
            **plan,
            "execution_status": "completed_with_limits",
            "results": {
                "type": "FeatureCollection",
                "features": features,
                "matched_feature_count": total_records,
                "thematic_rows_fetched": thematic_rows_fetched,
                "thematic_sources": thematic_source_stats,
                "thematic_complete": thematic_complete,
                "thematic_truncated": thematic_truncated,
                "thematic_geometry_deferred": app_filter_requested,
                "property_perimeter_total_matched": raw_perimeter_source_total,
                "property_perimeter_query_scope": "declared_app_car_codes" if app_filter_requested else "municipality",
                "property_code_filter_count": len(app_declared_codes) if app_filter_requested else None,
                "property_perimeter_returned_count": raw_perimeter_returned_count,
                "property_perimeter_filtered_count": perimeter_returned,
                "declared_app_filter": ({
                    "applied": True,
                    "theme_source_ids": sorted(app_filter_source_ids),
                    "matched_car_codes_in_theme_layer": len(app_declared_codes),
                    "matched_car_codes_with_perimeter": len(app_declared_codes.intersection(raw_perimeter_codes)),
                    "app_codes_without_matching_perimeter": len(app_declared_codes.difference(raw_perimeter_codes)),
                    "matching_perimeter_features": perimeter_returned,
                    "source_complete": all(item.get("complete") for item in app_filter_source_stats),
                    "theme_geometry_deferred": True,
                    "interpretation": "APP declarada no CAR; não é validação de APP legal nem de regularidade ambiental.",
                } if app_filter_requested else {"applied": False}),
                "property_perimeter_complete": perimeter_complete,
                "property_identity_complete": property_identity_complete,
                "property_perimeter_truncated": perimeter_truncated,
                "perimeter_source_error": "; ".join(perimeter_errors) if perimeter_errors else None,
                "perimeter_source_errors": perimeter_errors,
                "returned_feature_count": perimeter_returned + len(features),
                "map_geometry_mode": "viewport_on_demand",
                "map_geometry_source": "IBAMA ArcGIS · perímetros CAR",
                "distinct_property_codes": len(profiles),
                "property_perimeter_distinct_codes": len(raw_perimeter_codes),
                "property_perimeter_records_with_code": raw_perimeter_records_with_code,
                "property_perimeter_records_without_code": raw_perimeter_records_without_code,
                "property_perimeter_extra_features_for_existing_codes": raw_perimeter_extra_features,
                "property_profiles": profiles,
                "eligible_dataset_count": len(eligible),
                "thematic_source_count_selected": len(eligible),
                "thematic_source_count_queried": len(executed_enrichment_sources),
                "perimeter_source": perimeter_source,
                "failed_datasets": errors,
                "bi": bi,
            },
            "map_notice": (
                "Perímetros CAR são geometrias declaradas e podem conter sobreposições ou inconsistências. "
                "Feições temáticas são mostradas separadamente e não substituem o limite cadastral. "
                + ("O BI cobre o conjunto completo retornado pela fonte." if perimeter_complete else "O BI informa explicitamente o denominador carregado e não representa imóveis que não foram carregados.")
                + (
                    " A consulta das camadas temáticas selecionadas foi completa."
                    if thematic_complete is True else
                    " A consulta das camadas temáticas foi parcial ou interrompida; consulte a proveniência por conjunto."
                    if thematic_complete is False else
                    " Nenhuma camada temática local foi selecionada para enriquecimento."
                )
                + (" O limite de linhas temáticas por pesquisa foi atingido." if thematic_truncated else "")
            ),
        }
    except Exception as exc:
        unavailable = {
            "question": request.question,
            "mode": "deterministic_preview",
            "criteria": [],
            "unsupported_criteria": [{
                "concept": "search_execution",
                "requested_value": "failed",
                "reason": "A execução falhou antes de produzir resultados verificáveis; nenhuma geometria ou estatística deve ser apresentada como resultado.",
            }],
            "needs_clarification": False,
            "executable": False,
            "execution_status": "search_failed",
            "results": None,
            "message": f"Não foi possível executar a pesquisa ({type(exc).__name__}).",
        }
        return {**unavailable, "structured_plan": _structured_plan(unavailable, {"available": False, "source_registry": build_source_registry([])})}
