from app import coverage_api


def _catalog():
    return {"available": True, "concepts": {"municipality": {"sources": [{
        "file_name": "SP_Campinas_HIDROGRAFIA.csv",
        "coverage_metadata": {
            "schema_version": "1.0.0", "scope": "municipality", "completeness": "complete",
            "municipality": {"name": "Campinas", "uf": "SP", "ibge_code": "3509502"},
            "boundary": {"provider": "IBGE", "source_id": "ibge_intramunicipal_boundaries_2022_sp",
                "url": "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/",
                "reference_year": 2022},
            "validation": {"status": "validated", "method": "spatial_overlay_review",
                "validated_at": "2026-12-15", "reviewed_by": "equipe-tecnica"},
        },
    }]}}}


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
    assert result["coverage"]["page_size"] == 500
    assert result["coverage"]["max_features"] == coverage_api.MAX_FEATURES
    assert "limit" not in result["coverage"]
    assert result["coverage"]["has_more"] is True
    assert calls == [("Campinas", "SP", 500, 1000)]


def test_initial_coverage_map_marks_truncated_at_operational_limit(monkeypatch):
    monkeypatch.setattr(coverage_api, "_catalog", _catalog)
    monkeypatch.setattr(coverage_api, "fetch_property_perimeters", lambda *args, **kwargs: {
        "features": [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []}, "properties": {}}],
        "number_matched": 12000, "has_more": True, "source": "IBAMA test source"})
    result = coverage_api.coverage_map(municipality=None, uf=None, offset=9999, limit=500)
    assert result["coverage"]["page_size"] == 500
    assert result["coverage"]["max_features"] == coverage_api.MAX_FEATURES
    assert result["coverage"]["truncated"] is True
    assert result["coverage"]["has_more"] is False


def test_initial_coverage_map_returns_service_unavailable_when_source_times_out(monkeypatch):
    from fastapi import HTTPException
    import pytest

    monkeypatch.setattr(coverage_api, "_catalog", _catalog)

    def timeout(*args, **kwargs):
        raise RuntimeError("Serviço ArcGIS do IBAMA indisponível ou sem resposta no prazo.")

    monkeypatch.setattr(coverage_api, "fetch_property_perimeters", timeout)
    with pytest.raises(HTTPException) as error:
        coverage_api.coverage_map(municipality="Campinas", uf="SP", offset=0, limit=500)

    assert error.value.status_code == 503
    assert "temporariamente indisponível" in error.value.detail
