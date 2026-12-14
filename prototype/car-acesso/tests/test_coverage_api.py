from app import coverage_api


def _catalog():
    return {"available": True, "concepts": {"municipality": {"sources": [{"file_name": "SP_Campinas_HIDROGRAFIA.csv"}]}}}


def test_initial_coverage_map_returns_a_bounded_page(monkeypatch):
    features = [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []},
                 "properties": {"cod_imovel": f"CAR-{i}"}} for i in range(2050)]
    calls = []

    def fake_fetch(municipality, *, uf, limit, offset, timeout):
        calls.append((municipality, uf, limit, offset))
        return {"features": features[offset:offset + limit], "number_matched": len(features),
                "has_more": offset + limit < len(features), "source": "IBAMA test source"}

    monkeypatch.setattr(coverage_api, "_catalog", _catalog)
    monkeypatch.setattr(coverage_api, "fetch_property_perimeters", fake_fetch)
    result = coverage_api.coverage_map(municipality=None, uf=None, offset=1000, limit=500)
    assert len(result["features"]) == 500
    assert result["coverage"]["municipality"] == "Campinas"
    assert result["coverage"]["matched_count"] == 2050
    assert result["coverage"]["offset"] == 1000
    assert result["coverage"]["has_more"] is True
    assert calls == [("Campinas", "SP", 500, 1000)]


def test_initial_coverage_map_marks_truncated_at_operational_limit(monkeypatch):
    monkeypatch.setattr(coverage_api, "_catalog", _catalog)
    monkeypatch.setattr(coverage_api, "fetch_property_perimeters", lambda *args, **kwargs: {
        "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []}, "properties": {}}],
        "number_matched": 12000, "has_more": True, "source": "IBAMA test source"})
    result = coverage_api.coverage_map(municipality=None, uf=None, offset=9500, limit=500)
    assert result["coverage"]["truncated"] is True
    assert result["coverage"]["has_more"] is False
