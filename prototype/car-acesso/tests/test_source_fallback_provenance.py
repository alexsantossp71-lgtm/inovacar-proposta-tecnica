from app import search_intent_api as api


class _EmptyConnection:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, *_args, **_kwargs):
        return self

    def fetchall(self):
        return []


def _feature():
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": []},
        "properties": {
            "cod_imovel": "CAR-WFS-1",
            "municipio": "Campinas",
            "uf": "SP",
            "status_imovel": "AT",
            "feature_kind": "property_perimeter",
            "source_file": "SICAR WFS test",
        },
    }


def test_wfs_fallback_replaces_provenance_when_primary_returns_no_geometries(monkeypatch):
    calls = []

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": True,
        "concepts": {
            "municipality": {
                "available": True,
                "sources": [{"dataset_id": "campinas_car", "file_name": "SP_Campinas_CAR.csv"}],
            }
        },
    })
    monkeypatch.setattr(api, "connect", lambda: _EmptyConnection())
    monkeypatch.setattr(api, "resolve_municipality_uf", lambda _name: "SP")

    def empty_primary(_municipality, **_kwargs):
        calls.append("ibama")
        return {
            "features": [],
            "number_matched": None,
            "has_more": False,
            "source": "IBAMA empty result",
        }

    def wfs_fallback(_municipality, *, status, limit, offset):
        calls.append("wfs")
        return {
            "features": [_feature()],
            "number_matched": 1,
            "source": "SICAR WFS test",
        }

    monkeypatch.setattr(api, "fetch_arcgis_property_perimeters", empty_primary)
    monkeypatch.setattr(api, "fetch_wfs_property_perimeters", wfs_fallback)

    response = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    results = response["results"]
    selection = response["structured_plan"]["source_selection"]

    assert calls == ["ibama", "wfs"]
    assert results["perimeter_source"] == "SICAR WFS test"
    assert results["property_perimeter_total_matched"] == 1
    assert results["property_perimeter_returned_count"] == 1
    assert results["property_perimeter_complete"] is True
    assert results["bi"]["source"] == "SICAR WFS test"
    assert results["bi"]["source_total"] == 1
    assert selection["attempted_sources"] == ["ibama_car_arcgis", "sicar_wfs_sp"]
    assert selection["executed_sources"] == ["ibama_car_arcgis", "sicar_wfs_sp"]
