from app import search_intent_api


def _sample(source="test source"):
    return {
        "source": source,
        "layer": "test_layer",
        "number_matched": 7,
        "number_returned": 1,
        "crs": "EPSG:4326",
        "features": [{
            "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
            "properties": {"cod_imovel": "SECRET-CODE", "municipio": "Campinas", "uf": "SP"},
        }],
    }


def test_source_health_primary_does_not_expose_property_identifier(monkeypatch):
    def fake_fetch(municipality, **kwargs):
        assert municipality == "Campinas"
        assert kwargs["uf"] == "SP"
        assert kwargs["limit"] == 1
        assert kwargs["timeout"] == 20
        return _sample("IBAMA test source")

    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda name: "SP")
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_fetch)
    result = search_intent_api.source_health("Campinas")

    assert result["status"] == "available"
    assert result["matched_count"] == 7
    assert result["uf_tested"] == "SP"
    assert result["timeout_seconds"] == 20
    assert result["required_attributes_present"] is True
    assert result["crs"] == "EPSG:4326"
    assert result["fallback_used"] is False
    assert "SECRET-CODE" not in str(result)


def test_source_health_uses_sicar_wfs_when_primary_is_unavailable(monkeypatch):
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda name: "SP")
    monkeypatch.setattr(
        search_intent_api, "fetch_arcgis_property_perimeters",
        lambda *args, **kwargs: (_ for _ in ()).throw(TimeoutError()),
    )
    monkeypatch.setattr(
        search_intent_api, "fetch_wfs_property_perimeters",
        lambda municipality, **kwargs: _sample("SICAR WFS test source"),
    )

    result = search_intent_api.source_health("Campinas")

    assert result["status"] == "available"
    assert result["source"] == "SICAR WFS test source"
    assert result["fallback_used"] is True
    assert result["primary_source_error_type"] == "TimeoutError"
    assert "SECRET-CODE" not in str(result)


def test_source_health_reports_unavailable_when_both_sources_fail(monkeypatch):
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda name: "SP")
    monkeypatch.setattr(
        search_intent_api, "fetch_arcgis_property_perimeters",
        lambda *args, **kwargs: (_ for _ in ()).throw(TimeoutError()),
    )
    monkeypatch.setattr(
        search_intent_api, "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: (_ for _ in ()).throw(ConnectionError()),
    )
    result = search_intent_api.source_health("Campinas")
    assert result["status"] == "unavailable"
    assert result["primary_error_type"] == "TimeoutError"
    assert result["fallback_error_type"] == "ConnectionError"
