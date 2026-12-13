from contextlib import contextmanager

from app import search_intent_api
from app.search_intent_api import InterpretRequest


def test_search_fails_closed_when_no_property_perimeter_source_is_available(monkeypatch):
    class Cursor:
        def fetchall(self):
            return []

    class Connection:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def execute(self, *args):
            return Cursor()

    @contextmanager
    def fake_connect():
        yield Connection()

    def unavailable(*args, **kwargs):
        raise RuntimeError("source unavailable")

    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    monkeypatch.setattr(search_intent_api, "connect", fake_connect)
    monkeypatch.setattr(search_intent_api, "query_features", lambda *args, **kwargs: {"total": 0, "records": []})
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", unavailable)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", unavailable)

    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis ativos em Campinas")
    )

    assert result["execution_status"] == "perimeter_source_unavailable"
    assert result["results"] is None
    assert "Nenhum imóvel foi apresentado" in result["message"]
