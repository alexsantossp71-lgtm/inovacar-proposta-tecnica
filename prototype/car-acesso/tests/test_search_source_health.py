from app import search_intent_api


def test_source_health_diagnostic_does_not_expose_property_identifier(monkeypatch):
    def fake_fetch(municipality, **kwargs):
        assert municipality == "Campinas"
        assert kwargs["uf"] == "SP"
        assert kwargs["limit"] == 1
        assert kwargs["timeout"] == 20
        return {
            "source": "IBAMA test source",
            "layer": "car_publico_sp_a",
            "number_matched": 7,
            "number_returned": 1,
            "crs": "EPSG:4326",
            "features": [{
                "geometry": {"type": "Polygon", "coordinates": []},
                "properties": {"cod_imovel": "SECRET-CODE", "municipio": "Campinas", "uf": "SP"},
            }],
        }

    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda name: "SP")
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_fetch)
    result = search_intent_api.source_health("Campinas")

    assert result["status"] == "available"
    assert result["matched_count"] == 7
    assert result["uf_tested"] == "SP"
    assert result["timeout_seconds"] == 20
    assert result["required_attributes_present"] is True
    assert result["crs"] == "EPSG:4326"
    assert "SECRET-CODE" not in str(result)


def test_source_health_reports_unavailable_without_raising(monkeypatch):
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda name: "SP")
    monkeypatch.setattr(
        search_intent_api,
        "fetch_arcgis_property_perimeters",
        lambda *args, **kwargs: (_ for _ in ()).throw(TimeoutError()),
    )
    result = search_intent_api.source_health("Campinas")
    assert result["status"] == "unavailable"
    assert result["error_type"] == "TimeoutError"
