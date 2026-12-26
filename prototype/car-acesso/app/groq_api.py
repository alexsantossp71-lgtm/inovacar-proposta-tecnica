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


router = APIRouter(prefix="/api/v1/ai", tags=["Assistente de pesquisa com IA"])
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"
DEPRECATED_MODEL_REPLACEMENTS = {
    "llama-3.3-70b-versatile": DEFAULT_MODEL,
}
TIMEOUT_SECONDS = 15


class AIInterpretRequest(BaseModel):
    question: str = Field(min_length=5, max_length=2000)


class _NormalizedQuestion(BaseModel):
    normalized_question: str = Field(min_length=5, max_length=2000)


def _configured_model() -> str:
    configured = os.getenv("GROQ_MODEL", "").strip()
    if not configured:
        return DEFAULT_MODEL
    return DEPRECATED_MODEL_REPLACEMENTS.get(configured, configured)


def _safe_error_code(exc: Exception) -> str:
    if isinstance(exc, HTTPError):
        return "upstream_http_" + str(exc.code)
    if isinstance(exc, TimeoutError):
        return "upstream_timeout"
    if isinstance(exc, URLError):
        return "upstream_transport_error"
    if isinstance(exc, ValidationError):
        return "invalid_provider_json"
    if isinstance(exc, ValueError):
        known = {"numeric_tokens_changed", "location_added"}
        return str(exc) if str(exc) in known else "invalid_provider_response"
    return "provider_request_failed"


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


def _normalize_with_groq(question: str, api_key: str, model: str) -> str:
    payload = {
        "model": model,
        "max_completion_tokens": 600,
        "reasoning_effort": "low",
        "reasoning_format": "hidden",
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "normalized_question",
                "strict": True,
                "schema": {
                    "type": "object",
                    "properties": {
                        "normalized_question": {"type": "string"}
                    },
                    "required": ["normalized_question"],
                    "additionalProperties": False,
                },
            },
        },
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


@router.get("/status")
def ai_status() -> dict[str, Any]:
    """Expõe apenas se a integração está configurada; nunca revela a chave."""
    return {
        "provider": "groq",
        "configured": bool(os.getenv("GROQ_API_KEY", "").strip()),
        "model": _configured_model(),
    }


@router.post("/interpret")
def interpret_with_ai(request: AIInterpretRequest) -> dict[str, Any]:
    """Normaliza a pergunta; a rota de pesquisa existente executa a validação real."""
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    model = _configured_model()
    ai_status = "fallback"
    error_type: str | None = None
    error_code: str | None = None
    interpreted_question = request.question
    if api_key:
        try:
            interpreted_question = _normalize_with_groq(request.question, api_key, model)
            ai_status = "used"
        except Exception as exc:  # mantém a pesquisa determinística em qualquer falha do provedor
            error_type = type(exc).__name__
            error_code = _safe_error_code(exc)
    else:
        ai_status = "not_configured"

    return {
        "question": request.question,
        "normalized_question": interpreted_question,
        "ai_provider": "groq",
        "ai_model": model,
        "ai_status": ai_status,
        "ai_error_type": error_type,
        "ai_error_code": error_code,
        "ai_notice": (
            "A IA apenas normaliza a linguagem. A interpretação dos critérios, a disponibilidade "
            "das fontes e a execução permanecem no motor determinístico e no PostGIS."
        ),
    }
