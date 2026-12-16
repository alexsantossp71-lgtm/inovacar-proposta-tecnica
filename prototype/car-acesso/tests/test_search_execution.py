from contextlib import contextmanager

from app import search_intent_api
from app.search_intent_api import InterpretRequest


def test_execute_search_applies_sicar_filters_and_joins_thematic_evidence(monkeypatch):
    calls = {}

    class FakeCursor:
        def fetchall(self):
            return [({
                "dataset_id": "campinas_app",
                "geometry_column": "geom",
                "columns": [{"name": "cod_imovel"}, {"name": "municipio"}],
                "srs_id": 4674,
                "file_name": "SP_Campinas_APP.gpkg",
                "coverage_metadata": {
                    "schema_version": "1.0.0",
                    "scope": "municipality",
                    "completeness": "complete",
                    "municipality": {"name": "Campinas", "uf": "SP", "ibge_code": "3509502"},
                    "boundary": {
                        "provider": "IBGE",
                        "source_id": "ibge_intramunicipal_boundaries_2022_sp",
                        "url": "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/",
                        "reference_year": 2022,
                    },
                    "validation": {
                        "status": "validated",
                        "method": "spatial_overlay_review",
                        "validated_at": "2026-12-15",
                        "reviewed_by": "equipe-tecnica",
                    },
                }
            },)]

    class FakeConnection:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def execute(self, *args):
            return FakeCursor()

    @contextmanager
    def fake_connect():
        yield FakeConnection()

    def fake_query_features(dataset_id, **kwargs):
        calls["dataset_id"] = dataset_id
        calls["filters"] = kwargs["filters"]
        return {
            "total": 2,
            "records": [
                {"geometry": {"type": "Polygon", "coordinates": []}, "properties": {"cod_imovel": "CAR-1", "municipio": "Campinas", "nom_tema": "APP"}},
                {"geometry": {"type": "Polygon", "coordinates": []}, "properties": {"cod_imovel": "CAR-2", "municipio": "Campinas", "nom_tema": "APP"}},
            ],
        }

    def fake_perimeters(municipality, **kwargs):
        calls["arcgis"] = {"municipality": municipality, **kwargs}
        return {
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": []},
                    "properties": {
                        "cod_imovel": "CAR-1",
                        "municipio": "Campinas",
                        "declared_area_ha": 95.5,
                        "status_imovel": "AT",
                        "feature_kind": "property_perimeter",
                        "source_file": "SICAR WFS",
                    },
                },
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": []},
                    "properties": {
                        "cod_imovel": "CAR-1",
                        "municipio": "Campinas",
                        "declared_area_ha": 95.5,
                        "status_imovel": "AT",
                        "feature_kind": "property_perimeter",
                        "source_file": "SICAR WFS",
                    },
                },
                {
                    "type": "Feature",
                    "geometry": {"type": "Polygon", "coordinates": []},
                    "properties": {
                        "municipio": "Campinas",
                        "uf": "SP",
                        "feature_kind": "property_perimeter",
                        "source_file": "SICAR WFS",
                    },
                },
            ],
            "number_matched": 3,
            "source": "SICAR WFS",
        }

    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    monkeypatch.setattr(search_intent_api, "connect", fake_connect)
    monkeypatch.setattr(search_intent_api, "query_features", fake_query_features)
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_perimeters)
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("WFS fallback should not run")))

    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis ativos em Campinas")
    )

    assert result["execution_status"] == "completed_with_limits"
    assert calls["arcgis"]["municipality"] == "Campinas"
    assert calls["arcgis"]["uf"] == "SP"
    assert calls["arcgis"]["status"] == "AT"
    assert calls["arcgis"]["limit"] == 2000
    assert calls["arcgis"]["offset"] == 0
    assert calls["filters"] == {"municipio": {"$ilike": "Campinas"}}
    assert result["structured_plan"]["source_selection"]["executed_sources"] == ["ibama_car_arcgis"]
    assert result["structured_plan"]["source_selection"]["executed_enrichment_sources"] == ["campinas_app"]
    assert result["results"]["property_perimeter_returned_count"] == 3
    assert result["results"]["distinct_property_codes"] == 1
    assert result["results"]["property_perimeter_distinct_codes"] == 1
    assert result["results"]["property_perimeter_records_with_code"] == 2
    assert result["results"]["property_perimeter_records_without_code"] == 1
    assert result["results"]["property_perimeter_extra_features_for_existing_codes"] == 1
    assert [item["properties"].get("cod_imovel") for item in result["results"]["features"]] == ["CAR-1", "CAR-1", None, "CAR-1"]
    profile = result["results"]["property_profiles"][0]
    assert profile["perimeter_available"] is True
    assert profile["declared_area_ha"] == 95.5
    assert profile["themes"] == ["APP"]



def test_execute_search_blocks_area_filter_until_source_unit_is_verified(monkeypatch):
    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis com mais de 80 hectares em Campinas")
    )
    assert result["execution_status"] == "blocked_by_unavailable_criteria"
    area_criterion = next(item for item in result["unsupported_criteria"] if item["concept"] == "property_area")
    assert "unidade" in area_criterion["reason"]
    assert "não foi confirmada documentalmente" in area_criterion["reason"]
