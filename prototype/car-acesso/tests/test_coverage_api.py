from app import coverage_api


def test_initial_coverage_map_pages_all_available_features(monkeypatch):
    calls = []
    features = [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []},
                 "properties": {"cod_imovel": f"CAR-{i}"}} for i in range(2050)]

    def fake_fetch(municipality, *, uf, limit, offset, timeout):
        calls.append((municipality, uf, limit, offset))
        return {"features": features[offset:offset + limit],
                "number_matched": len(features), "source": "IBAMA test source"}

    monkeypatch.setattr(coverage_api, "_catalog", lambda: {"available": True, "concepts": {"municipality": {"sources": [{"file_name": "SP_Campinas_HIDROGRAFIA.csv"}]}}})
    monkeypatch.setattr(coverage_api, "fetch_property_perimeters", fake_fetch)
    result = coverage_api.coverage_map()
    assert result["coverage"]["municipality"] == "Campinas"
    assert result["coverage"]["matched_count"] == 2050
    assert result["coverage"]["returned_count"] == 2050
    assert result["coverage"]["complete"] is True
    assert [call[3] for call in calls] == [0, 1000, 2000]


def test_initial_coverage_map_marks_truncated_source(monkeypatch):
    monkeypatch.setattr(coverage_api, "_catalog", lambda: {"available": True, "concepts": {"municipality": {"sources": [{"file_name": "SP_Campinas_HIDROGRAFIA.csv"}]}}})
    monkeypatch.setattr(coverage_api, "fetch_property_perimeters", lambda *args, **kwargs: {
        "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []}, "properties": {}}],
        "number_matched": 12000, "source": "IBAMA test source"})
    result = coverage_api.coverage_map()
    assert result["coverage"]["truncated"] is True
    assert result["coverage"]["complete"] is False
