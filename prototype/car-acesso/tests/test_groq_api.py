import json
from contextlib import contextmanager
from urllib.error import URLError

from app import groq_api


def test_ai_endpoint_falls_back_without_groq_key(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    result = groq_api.interpret_with_ai(groq_api.AIInterpretRequest(question="Imóveis maiores que 20 hectares"))

    assert result["ai_status"] == "not_configured"
    assert result["question"] == "Imóveis maiores que 20 hectares"
    assert result["normalized_question"] == "Imóveis maiores que 20 hectares"
    assert result["ai_error_type"] is None
    assert result["ai_provider"] == "groq"


def test_groq_normalization_preserves_numbers_and_calls_json_mode(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "normalized_question": "Encontre imóveis com área superior a 20 hectares"
                        })
                    }
                }]
            }).encode()

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr(groq_api, "urlopen", fake_urlopen)
    normalized = groq_api._normalize_with_groq(
        "Imóveis acima de 20 ha", "test-secret", "llama-3.3-70b-versatile"
    )

    assert normalized == "Encontre imóveis com área superior a 20 hectares"
    assert captured["timeout"] == groq_api.TIMEOUT_SECONDS
    payload = json.loads(captured["request"].data.decode())
    assert payload["response_format"] == {"type": "json_object"}
    assert captured["request"].headers["Authorization"] == "Bearer test-secret"


def test_groq_rejects_changed_numeric_threshold(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "choices": [{
                    "message": {
                        "content": json.dumps({"normalized_question": "Imóveis acima de 30 hectares"})
                    }
                }]
            }).encode()

    monkeypatch.setattr(groq_api, "urlopen", lambda *_args, **_kwargs: FakeResponse())

    try:
        groq_api._normalize_with_groq("Imóveis acima de 20 hectares", "test-secret", "test-model")
    except ValueError as exc:
        assert str(exc) == "numeric_tokens_changed"
    else:
        raise AssertionError("A IA não pode alterar o valor numérico da consulta.")


def test_groq_rejects_added_explicit_location(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({
                "choices": [{
                    "message": {
                        "content": json.dumps({"normalized_question": "Imóveis em Campinas com mais de 20 hectares"})
                    }
                }]
            }).encode()

    monkeypatch.setattr(groq_api, "urlopen", lambda *_args, **_kwargs: FakeResponse())

    try:
        groq_api._normalize_with_groq("Imóveis com mais de 20 hectares", "test-secret", "test-model")
    except ValueError as exc:
        assert str(exc) == "location_added"
    else:
        raise AssertionError("A IA não pode inventar uma localidade.")



def test_status_reports_configuration_without_exposing_secret(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "never-return-this-secret")
    monkeypatch.setenv("GROQ_MODEL", "test-model")

    result = groq_api.ai_status()

    assert result == {
        "provider": "groq",
        "configured": True,
        "model": "test-model",
    }
    assert "never-return-this-secret" not in str(result)
