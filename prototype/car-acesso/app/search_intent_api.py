"""Interpretação determinística inicial de perguntas territoriais.

Este módulo NÃO executa consultas nem usa IA. Ele converte padrões explícitos
em critérios candidatos e marca como não avaliáveis conceitos sem fonte validada.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.postgis import connect, dsn_configured
from app.semantic_catalog import build_semantic_catalog

router = APIRouter(prefix="/api/v1/search", tags=["Pesquisa territorial"])


class InterpretRequest(BaseModel):
    question: str = Field(min_length=5, max_length=2000)


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def _catalog() -> dict[str, Any]:
    if not dsn_configured():
        return {"available": False, "concepts": {}}
    with connect() as conn:
        rows = conn.execute(
            "SELECT metadata FROM car_datasets ORDER BY dataset_id"
        ).fetchall()
    payload = build_semantic_catalog([row[0] for row in rows])
    return {
        "available": True,
        "concepts": {item["concept_id"]: item for item in payload["concepts"]},
    }


def interpret_question(question: str, catalog: dict[str, Any]) -> dict[str, Any]:
    """Extrai somente critérios reconhecidos por padrões explícitos e expõe lacunas."""
    text = _normalize(question)
    concepts = catalog.get("concepts", {})
    criteria: list[dict[str, Any]] = []
    unsupported: list[dict[str, str]] = []

    area = re.search(
        r"(?:mais de|acima de|maior que|superior a)\s*(\d+(?:[.,]\d+)?)\s*(?:ha|hectares?)\b",
        text,
    )
    if area:
        value = float(area.group(1).replace(",", "."))
        unsupported.append({
            "concept": "property_area",
            "requested_value": value,
            "unit": "ha",
            "reason": (
                "O catálogo atual confirma área de feições temáticas, não a área total "
                "do imóvel. É necessário validar uma fonte de perímetros/área cadastral."
            ),
        })

    distance = re.search(
        r"(?:ate|a|num raio de)\s*(\d+(?:[.,]\d+)?)\s*(?:m|metros?)\s*(?:de|dos|das)\s*(?:cursos? d[’']agua|rios|hidrografia)",
        text,
    )
    if distance or any(term in text for term in ("perto de rios", "proximo de rios", "cursos d'agua", "cursos dagua")):
        requested = float(distance.group(1).replace(",", ".")) if distance else None
        unsupported.append({
            "concept": "distance_to_hydrography",
            "requested_value": str(requested) if requested is not None else "não especificado",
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
            "unit": "%",
            "reason": (
                "A presença de uma camada de vegetação não define, por si só, "
                "o percentual dentro do imóvel. Faltam perímetro validado, período "
                "e método de cálculo confirmados."
            ),
        })

    if any(term in text for term in ("situacao", "status", "pendente", "suspenso", "cancelado", "ativo")):
        concept = concepts.get("declared_status", {})
        if concept.get("available"):
            criteria.append({
                "concept": "declared_status",
                "operator": "mentioned",
                "status": "candidate",
                "sources": concept.get("sources", []),
                "definition": concept.get("definition"),
                "caution": concept.get("caution"),
            })
        else:
            unsupported.append({
                "concept": "declared_status",
                "requested_value": "situação cadastral",
                "unit": "",
                "reason": "Não há fonte com o campo de situação disponível no catálogo carregado.",
            })

    return {
        "question": question,
        "mode": "deterministic_preview",
        "criteria": criteria,
        "unsupported_criteria": unsupported,
        "needs_clarification": not criteria and not unsupported,
        "executable": False,
        "execution_status": "not_implemented",
        "message": (
            "Esta versão apenas interpreta padrões reconhecidos. Nenhuma consulta foi "
            "executada e nenhum imóvel foi selecionado. Critérios não comprovados "
            "permanecem explicitamente não avaliáveis."
        ),
        "catalog_available": catalog.get("available", False),
    }


@router.post("/interpret")
def interpret_search(request: InterpretRequest) -> dict[str, Any]:
    try:
        catalog = _catalog()
    except Exception as exc:
        # Não vazar DSN, credenciais ou detalhes internos da conexão.
        return {
            "question": request.question,
            "mode": "deterministic_preview",
            "criteria": [],
            "unsupported_criteria": [],
            "needs_clarification": True,
            "executable": False,
            "execution_status": "catalog_unavailable",
            "message": f"Não foi possível consultar o catálogo semântico ({type(exc).__name__}).",
            "catalog_available": False,
        }
    return interpret_question(request.question, catalog)
