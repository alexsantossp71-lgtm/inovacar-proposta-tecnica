"""Typed, auditable representation of natural-language territorial searches.

This layer does not query data sources. It translates the conservative parser's
output into a stable API contract and preserves unsupported criteria as blockers.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceCandidate(BaseModel):
    dataset_id: str | None = None
    source_name: str | None = None
    layer: str | None = None
    file_name: str | None = None
    dataset_type: str | None = None
    row_count: int | None = None
    has_geometry: bool | None = None
    geometry_type: str | None = None
    srid: int | None = None
    coverage: str | None = None
    coverage_metadata: dict[str, Any] | None = None
    source_version: str | None = None
    captured_at: str | None = None
    source_license: str | None = None


class SearchLocation(BaseModel):
    kind: Literal["municipality", "submunicipal_area", "state", "region", "unknown"]
    name: str
    resolution: Literal["explicit", "inferred", "default", "unresolved"]
    uf: str | None = None
    parent_name: str | None = None
    source_candidates: list[SourceCandidate] = Field(default_factory=list)
    note: str | None = None


class SearchCriterion(BaseModel):
    concept: str
    operator: Literal[
        "eq", "gt", "gte", "lt", "lte", "within", "outside", "near",
        "far", "intersects", "overlaps", "contains", "unknown",
    ] = "unknown"
    value: Any | None = None
    unit: str | None = None
    method: str | None = None
    status: Literal["candidate", "inferred", "blocked"] = "candidate"
    confidence: float = Field(ge=0, le=1)
    source_candidates: list[SourceCandidate] = Field(default_factory=list)
    explanation: str | None = None


class SearchAmbiguity(BaseModel):
    code: Literal["missing_parameter", "unsupported_criterion", "unresolved_location"]
    concept: str
    requested_value: Any | None = None
    blocking: bool = True
    explanation: str


class SearchCoverage(BaseModel):
    scope: Literal["requested_location", "inferred_single_municipality", "unknown"]
    municipality: str | None = None
    note: str


class SearchExecution(BaseModel):
    status: Literal["ready", "blocked", "needs_clarification"]
    executable: bool


class SearchPlan(BaseModel):
    schema_version: Literal["1.0.0"] = "1.0.0"
    question: str
    location: SearchLocation | None = None
    criteria: list[SearchCriterion] = Field(default_factory=list)
    source_candidates: list[SourceCandidate] = Field(default_factory=list)
    ambiguities: list[SearchAmbiguity] = Field(default_factory=list)
    coverage: SearchCoverage
    confidence: float = Field(ge=0, le=1)
    confidence_basis: str = "Correspondência determinística por regras; não representa probabilidade estatística."
    execution: SearchExecution
    source_selection: dict[str, Any] | None = None


_OPERATOR_MAP = {
    "=": "eq",
    "==": "eq",
    "eq": "eq",
    ">": "gt",
    "gt": "gt",
    ">=": "gte",
    "gte": "gte",
    "<": "lt",
    "lt": "lt",
    "<=": "lte",
    "lte": "lte",
    "within": "within",
    "outside": "outside",
    "near": "near",
    "far": "far",
    "intersects": "intersects",
    "overlaps": "overlaps",
    "contains": "contains",
}


def _source_candidates(items: Any) -> list[SourceCandidate]:
    candidates: list[SourceCandidate] = []
    seen: set[tuple[str | None, str | None, str | None]] = set()
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        candidate = SourceCandidate(
            dataset_id=item.get("dataset_id"),
            source_name=item.get("source") or item.get("name"),
            layer=item.get("layer"),
            file_name=item.get("file_name"),
            dataset_type=item.get("dataset_type"),
            row_count=item.get("row_count"),
            has_geometry=item.get("has_geometry"),
            geometry_type=item.get("geometry_type"),
            srid=item.get("srid") or item.get("srs_id"),
            coverage=item.get("coverage"),
            coverage_metadata=item.get("coverage_metadata"),
            source_version=item.get("source_version"),
            captured_at=item.get("captured_at"),
            source_license=item.get("source_license"),
        )
        identity = (candidate.dataset_id, candidate.file_name, candidate.layer)
        if identity not in seen:
            seen.add(identity)
            candidates.append(candidate)
    return candidates


def build_search_plan(interpretation: dict[str, Any]) -> dict[str, Any]:
    """Convert parser output into a stable plan without inventing executability."""
    raw_question = str(interpretation.get("question") or "")
    parsed_criteria = interpretation.get("criteria") or []
    unsupported = interpretation.get("unsupported_criteria") or []

    municipality = next(
        (item for item in parsed_criteria if item.get("concept") == "municipality"),
        None,
    )
    submunicipal = next(
        (item for item in unsupported if item.get("concept") == "neighborhood_scope"),
        None,
    )

    location: SearchLocation | None = None
    if submunicipal:
        location = SearchLocation(
            kind="submunicipal_area",
            name=str(submunicipal.get("requested_value") or "Localidade não identificada"),
            resolution="unresolved",
            parent_name=str(municipality.get("value")) if municipality else None,
            source_candidates=_source_candidates(municipality.get("sources") if municipality else []),
            note=str(submunicipal.get("reason") or "Limite oficial da localidade ainda não validado."),
        )
    elif municipality:
        inferred = municipality.get("status") == "inferred_scope"
        defaulted = municipality.get("status") == "default"
        location = SearchLocation(
            kind="municipality",
            name=str(municipality.get("value") or ""),
            resolution="inferred" if inferred else "default" if defaulted else "explicit",
            source_candidates=_source_candidates(municipality.get("sources")),
            note=str(municipality.get("caution") or "") or None,
        )

    criteria: list[SearchCriterion] = []
    for item in parsed_criteria:
        concept = str(item.get("concept") or "unknown")
        inferred = item.get("status") == "inferred_scope"
        raw_operator = str(item.get("operator") or ("=" if concept in {"municipality", "declared_status"} else "unknown"))
        criteria.append(SearchCriterion(
            concept=concept,
            operator=_OPERATOR_MAP.get(raw_operator, "unknown"),
            value=item.get("value"),
            unit=item.get("unit"),
            method=(
                "municipality_attribute_filter" if concept == "municipality"
                else "declared_status_filter" if concept == "declared_status"
                else "car_declared_theme_join" if concept == "declared_app_presence"
                else str(item.get("measurement_method")) if concept == "property_area" and item.get("measurement_method")
                else None
            ),
            status="inferred" if inferred else "candidate",
            confidence=0.85 if inferred else 0.95,
            source_candidates=_source_candidates(item.get("sources")),
            explanation=str(item.get("caution") or "") or None,
        ))

    ambiguities: list[SearchAmbiguity] = []
    for item in unsupported:
        concept = str(item.get("concept") or "unknown")
        requested_value = item.get("requested_value")
        if concept == "neighborhood_scope":
            code = "unresolved_location"
        elif requested_value in (None, "", "não especificado"):
            code = "missing_parameter"
        else:
            code = "unsupported_criterion"
        ambiguities.append(SearchAmbiguity(
            code=code,
            concept=concept,
            requested_value=requested_value,
            explanation=str(item.get("reason") or "O critério ainda não pode ser avaliado com segurança."),
        ))
        criteria.append(SearchCriterion(
            concept=concept,
            operator=_OPERATOR_MAP.get(str(item.get("operator") or ""), "unknown"),
            value=requested_value,
            unit=item.get("unit"),
            method=None,
            status="blocked",
            confidence=0.9,
            source_candidates=_source_candidates(item.get("sources")),
            explanation=str(item.get("reason") or "") or None,
        ))

    all_sources = _source_candidates([
        source
        for item in parsed_criteria
        for source in (item.get("sources") or [])
    ])
    if not location:
        coverage = SearchCoverage(
            scope="unknown",
            note="A pergunta não identificou uma localidade nem uma cobertura municipal única.",
        )
    elif location.resolution == "default":
        coverage = SearchCoverage(
            scope="requested_location",
            municipality=location.name,
            note="Campinas/SP foi aplicado como escopo padrão do protótipo porque a pergunta não informou localidade; isso não representa cobertura nacional.",
        )
    elif location.resolution == "inferred":
        coverage = SearchCoverage(
            scope="inferred_single_municipality",
            municipality=location.name,
            note="A localidade foi inferida a partir de metadados explícitos, completos e validados contra limite oficial; isso não representa cobertura nacional.",
        )
    elif location.kind == "submunicipal_area" and location.parent_name:
        coverage = SearchCoverage(
            scope="inferred_single_municipality",
            municipality=location.parent_name,
            note=(
                f"O município de referência ({location.parent_name}) foi inferido pela única cobertura municipal identificada no catálogo. "
                f"A localidade menor ({location.name}) permanece sem limite oficial validado; a busca não será recortada por aproximação."
            ),
        )
    else:
        coverage = SearchCoverage(
            scope="requested_location",
            municipality=location.name if location.kind == "municipality" else location.parent_name,
            note="A abrangência solicitada deve ser confirmada pelas fontes efetivamente consultadas.",
        )

    executable = bool(interpretation.get("executable")) and not ambiguities
    if executable:
        execution_status = "ready"
    elif ambiguities:
        execution_status = "blocked"
    else:
        execution_status = "needs_clarification"

    confidences = [item.confidence for item in criteria]
    confidence = min(confidences) if confidences else 0.0

    return SearchPlan(
        question=raw_question,
        location=location,
        criteria=criteria,
        source_candidates=all_sources,
        ambiguities=ambiguities,
        coverage=coverage,
        confidence=confidence,
        execution=SearchExecution(status=execution_status, executable=executable),
    ).model_dump(mode="json")
