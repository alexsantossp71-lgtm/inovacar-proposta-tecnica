"""Assistente Groq para normalização de perguntas do InovaCAR.

A IA não consulta dados, não gera SQL e não decide se um critério é executável.
Sua única função é normalizar a linguagem; a interpretação determinística e
as validações existentes continuam sendo a autoridade para montar o plano.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request as UrlRequest, urlopen

from fastapi import APIRouter
from pydantic import BaseModel, Field, ValidationError

from app.search_intent_api import _catalog, _structured_plan, interpret_question

router = APIRouter(prefix="/api/v1/ai", tags=["Assistente de pesquisa com IA"])
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "llama-3.3-70b-versatile"
TIMEOUT_SECONDS = 15


class AIInterpretRequest(BaseModel):
    question: str = Field(min_length=5, max_length=2000)


class _NormalizedQuestion(BaseModel):
    normalized_question: str = Field(min_length=5, max_length=2000)


def _numeric_tokens(value: str) -> list[str]:
    return re.findall(r"(?<![A-Za-z])\d+(?:[.,]\d+)?", value)


def _explicit_location_phrases(value: str) -> set[str]:
    matches = re.findall(
        r"\b(?:em|no município de|no municipio de|na cidade de)\s+"
        r"([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ .'-]{1,60}?)(?=[,.;]|\s+(?:com|que|e|acima|abaixo|maior|menor|proximo|perto)\b|$)",
        value,
        re.IGNORECASE,
    )
    return {re.sub(r"\s+", " ", item.strip(" .,-")).casefold() for item in matches}


def _deterministic_result(question: str) -> dict[str, Any]:
    catalog = _catalog()
    interpretation = interpret_question(question, catalog)
    return {
        **interpretation,
        "structured_plan": _structured_plan(interpretation, catalog),
    }


def _normalize_with_groq(question: str, api_key: str, model: str) -> str:
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 350,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Você normaliza perguntas de pesquisa territorial em português brasileiro. "
                    "Responda somente JSON com a chave normalized_question. Reescreva a pergunta "
                    "de forma clara para um interpretador determinístico. Preserve TODOS os "
                    "critérios, operadores, números, unidades, localidades e negações originais. "
                    "Não acrescente filtros, localidades, dados, conclusões ou critérios que não "
                    "estejam explicitamente na pergunta. Não responda à pergunta. Não gere SQL."
                ),
            },
            {"role": "user", "content": question},
        ],
    }
    request = UrlRequest(
        GROQ_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "InovaCAR/1.0",
        },
        method="POST",
    )
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        body = json.loads(response.read().decode("utf-8"))
    content = body["choices"][0]["message"]["content"]
    parsed = _NormalizedQuestion.model_validate_json(content)
    normalized = parsed.normalized_question.strip()
    if _numeric_tokens(question) != _numeric_tokens(normalized):
        raise ValueError("numeric_tokens_changed")
    original_locations = _explicit_location_phrases(question)
    normalized_locations = _explicit_location_phrases(normalized)
    if not normalized_locations.issubset(original_locations):
        raise ValueError("location_added")
    return normalized


@router.post("/interpret")
def interpret_with_ai(request: AIInterpretRequest) -> dict[str, Any]:
    """Normaliza linguagem com Groq e delega todo o plano ao interpretador seguro."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    model = os.getenv("GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    ai_status = "fallback"
    error_type: str | None = None
    interpreted_question = request.question
    if api_key:
        try:
            interpreted_question = _normalize_with_groq(request.question, api_key, model)
            ai_status = "used"
        except (HTTPError, URLError, TimeoutError, ValueError, KeyError, IndexError, TypeError, ValidationError) as exc:
            error_type = type(exc).__name__
        except Exception as exc:  # fail closed to the existing deterministic parser
            error_type = type(exc).__name__
    else:
        ai_status = "not_configured"

    try:
        result = _deterministic_result(interpreted_question)
    except Exception as exc:
        return {
            "question": request.question,
            "normalized_question": interpreted_question,
            "ai_provider": "groq",
            "ai_model": model,
            "ai_status": "fallback_error",
            "ai_error_type": error_type,
            "execution_status": "catalog_unavailable",
            "executable": False,
            "results": None,
            "message": f"Não foi possível interpretar a consulta ({type(exc).__name__}).",
        }

    return {
        **result,
        "question": request.question,
        "normalized_question": interpreted_question,
        "ai_provider": "groq",
        "ai_model": model,
        "ai_status": ai_status,
        "ai_error_type": error_type,
        "ai_notice": (
            "A IA apenas normalizou a linguagem. Os critérios, a disponibilidade das fontes "
            "e a execução continuam sob validação determinística; nenhum resultado foi gerado pela IA."
        ),
    }
