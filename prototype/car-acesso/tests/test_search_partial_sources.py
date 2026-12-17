from app import search_intent_api as api


class FakeConnection:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, *_args, **_kwargs):
        return self

    def fetchall(self):
        return []


def _perimeter(code):
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": []},
        "properties": {
            "cod_imovel": code,
            "municipio": "Campinas",
            "uf": "SP",
            "status_imovel": "AT",
            "feature_kind": "property_perimeter",
            "source_file": "SICAR WFS test",
            "declared_area_unit": "not_verified",
        },
    }


def test_bi_reports_source_errors_without_hiding_completeness():
    bi = api._build_research_bi(
        [{"cod_imovel": "CAR-1", "municipio": "Campinas", "declared_status": "AT"}],
        source_total=1,
        perimeter_returned=1,
        complete=True,
        truncated=False,
        source="SICAR WFS test",
        source_errors=["IBAMA ArcGIS: RuntimeError"],
    )

    assert bi["complete"] is True
    assert bi["source_errors"] == ["IBAMA ArcGIS: RuntimeError"]
    assert "completude final está indicada separadamente" in bi["notice"]


def test_wfs_fallback_paginates_until_source_total(monkeypatch):
    calls = []

    def fail_arcgis(*_args, **_kwargs):
        raise RuntimeError("IBAMA indisponível")

    def fake_wfs(_municipality, *, status, limit, offset):
        calls.append((status, limit, offset))
        total = 101
        count = min(limit, total - offset)
        return {
            "features": [_perimeter(f"CAR-{index}") for index in range(offset, offset + count)],
            "number_matched": total,
            "source": "SICAR WFS test",
        }

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [
            {"dataset_id": "campinas", "file_name": "SP_Campinas_CAR.csv"}
        ]}},
    })
    monkeypatch.setattr(api, "connect", lambda: FakeConnection())
    monkeypatch.setattr(api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(api, "fetch_arcgis_property_perimeters", fail_arcgis)
    monkeypatch.setattr(api, "fetch_wfs_property_perimeters", fake_wfs)

    result = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    payload = result["results"]

    assert calls == [(None, 100, 0), (None, 100, 100)]
    assert payload["property_perimeter_returned_count"] == 101
    assert payload["property_perimeter_total_matched"] == 101
    assert payload["property_perimeter_complete"] is True
    assert payload["perimeter_source_error"] == "RuntimeError"
    assert payload["perimeter_source_errors"] == ["RuntimeError"]
    assert payload["bi"]["complete"] is True
    assert payload["bi"]["profiles_count"] == 101
    source_selection = result["structured_plan"]["source_selection"]
    assert source_selection["attempted_sources"] == ["ibama_car_arcgis", "sicar_wfs_sp"]
    assert source_selection["executed_sources"] == ["sicar_wfs_sp"]
    assert source_selection["failed_sources"] == [{"source_id": "ibama_car_arcgis", "error": "RuntimeError"}]


def test_arcgis_mid_pagination_failure_is_exposed_as_partial_result(monkeypatch):
    calls = []

    def fake_arcgis(_municipality, *, uf, status, limit, offset, timeout, return_geometry=True):
        calls.append(offset)
        if offset:
            raise TimeoutError("timeout após a primeira página")
        return {
            "features": [_perimeter(f"CAR-{index}") for index in range(limit)],
            "number_matched": 2001,
            "has_more": True,
            "source": "IBAMA ArcGIS test",
        }

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [
            {"dataset_id": "campinas", "file_name": "SP_Campinas_CAR.csv"}
        ]}},
    })
    monkeypatch.setattr(api, "connect", lambda: FakeConnection())
    monkeypatch.setattr(api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(api, "fetch_arcgis_property_perimeters", fake_arcgis)

    result = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    payload = result["results"]

    assert calls == [0, 2000]
    assert payload["property_perimeter_returned_count"] == 2000
    assert payload["property_perimeter_total_matched"] == 2001
    assert payload["property_perimeter_complete"] is False
    assert payload["perimeter_source_error"] == "TimeoutError"
    assert payload["bi"]["complete"] is False
    assert payload["bi"]["source_errors"] == ["TimeoutError"]
    assert "completude final está indicada separadamente" in payload["bi"]["notice"]
    source_selection = result["structured_plan"]["source_selection"]
    assert source_selection["attempted_sources"] == ["ibama_car_arcgis"]
    assert source_selection["executed_sources"] == ["ibama_car_arcgis"]
    assert source_selection["failed_sources"] == [{"source_id": "ibama_car_arcgis", "error": "TimeoutError"}]
