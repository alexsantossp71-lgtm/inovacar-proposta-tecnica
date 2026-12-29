from contextlib import contextmanager

import pytest

from app import search_intent_api
from app.search_intent_api import InterpretRequest
from app.search_plan import build_search_plan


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
    assert result["results"]["property_identity_complete"] is False
    assert result["results"]["property_perimeter_complete"] is False
    assert result["results"]["bi"]["complete"] is False
    assert result["results"]["bi"]["scope"] == "returned_subset"
    assert result["results"]["bi"]["denominator"] == 1
    assert result["results"]["property_perimeter_extra_features_for_existing_codes"] == 1
    assert [item["properties"].get("cod_imovel") for item in result["results"]["features"]] == ["CAR-1"]
    assert result["results"]["returned_feature_count"] == 4
    assert result["results"]["map_geometry_mode"] == "viewport_on_demand"
    profile = result["results"]["property_profiles"][0]
    assert profile["perimeter_available"] is True
    assert profile["declared_area_ha"] == 95.5
    assert profile["themes"] == ["APP"]



def test_interpret_question_defaults_to_campinas_when_location_is_omitted():
    result = search_intent_api.interpret_question(
        "Quantas propriedades têm mais de 100 hectares?",
        {"available": True, "concepts": {}},
    )

    municipality = next(item for item in result["criteria"] if item["concept"] == "municipality")
    area = next(item for item in result["criteria"] if item["concept"] == "property_area")

    assert municipality["value"] == "Campinas"
    assert municipality["status"] == "default"
    assert municipality["scope_resolution"] == "configured_prototype_default"
    assert "não representa cobertura nacional" in municipality["caution"]
    assert area["operator"] == "gt"
    assert area["value"] == 100
    assert result["executable"] is True


def test_interpret_question_keeps_explicit_municipality_instead_of_default():
    result = search_intent_api.interpret_question(
        "Encontre imóveis com mais de 100 hectares em Valinhos",
        {"available": True, "concepts": {}},
    )

    municipality = next(item for item in result["criteria"] if item["concept"] == "municipality")
    assert municipality["value"] == "Valinhos"
    assert municipality["status"] == "candidate"
    assert "scope_resolution" not in municipality


def test_interpret_question_uses_geometric_area_as_a_candidate_filter():
    result = search_intent_api.interpret_question(
        "Encontre imóveis com mais de 80 hectares em Campinas",
        {"available": True, "concepts": {}},
    )
    area_criterion = next(item for item in result["criteria"] if item["concept"] == "property_area")
    assert area_criterion["operator"] == "gt"
    assert area_criterion["value"] == 80
    assert area_criterion["measurement_method"] == "unioned_perimeter_geometry_epsg_6933"
    assert not any(item["concept"] == "property_area" for item in result["unsupported_criteria"])
    plan = build_search_plan(result)
    structured_area = next(item for item in plan["criteria"] if item["concept"] == "property_area")
    assert structured_area["method"] == "unioned_perimeter_geometry_epsg_6933"


def test_calculate_perimeter_area_ha_normalizes_extra_geojson_ordinates_to_xy():
    polygon_3d = {
        "type": "Polygon",
        "coordinates": [[
            [-47.06, -22.91, 812.0], [-47.05, -22.91, 813.0],
            [-47.05, -22.90, 814.0], [-47.06, -22.90, 815.0],
            [-47.06, -22.91, 812.0],
        ]],
    }
    normalized = search_intent_api._normalize_polygon_coordinates_xy(polygon_3d)
    assert all(len(position) == 2 for position in normalized["coordinates"][0])
    areas = search_intent_api._calculate_perimeter_area_ha([{
        "geometry": polygon_3d,
        "properties": {"cod_imovel": "CAR-AREA-3D"},
    }])
    assert areas["CAR-AREA-3D"] > 0


def test_calculate_perimeter_area_ha_ignores_non_xy_ordinates():
    # A medição planimétrica usa XY. A fonte pode publicar valores auxiliares
    # em Z/M; eles não podem invalidar coordenadas XY válidas.
    polygon = {
        "type": "Polygon",
        "coordinates": [[
            [-47.06, -22.91, None], [-47.05, -22.91, "M"],
            [-47.05, -22.90, 814.0], [-47.06, -22.90, 815.0],
            [-47.06, -22.91, None],
        ]],
    }
    normalized = search_intent_api._normalize_polygon_coordinates_xy(polygon)
    assert all(len(position) == 2 for position in normalized["coordinates"][0])
    areas = search_intent_api._calculate_perimeter_area_ha([{
        "geometry": polygon,
        "properties": {"cod_imovel": "CAR-AREA-XY-ONLY"},
    }])
    assert areas["CAR-AREA-XY-ONLY"] > 0


def test_calculate_perimeter_area_ha_unions_duplicate_geometries_by_car_code():
    polygon = {
        "type": "Polygon",
        "coordinates": [[[-47.06, -22.91], [-47.05, -22.91], [-47.05, -22.90],
                         [-47.06, -22.90], [-47.06, -22.91]]],
    }
    features = [
        {"geometry": polygon, "properties": {"cod_imovel": "CAR-AREA-1"}},
        {"geometry": polygon, "properties": {"cod_imovel": "CAR-AREA-1"}},
    ]
    areas = search_intent_api._calculate_perimeter_area_ha(features)
    assert 100 < areas["CAR-AREA-1"] < 130


def test_perimeter_area_is_preserved_in_profiles_and_bi_distribution():
    features = [
        {"geometry": None, "properties": {
            "cod_imovel": "CAR-BI-1", "municipio": "Campinas",
            "feature_kind": "property_perimeter", "perimeter_area_ha": 113.6,
            "status_imovel": "AT",
        }},
        {"geometry": None, "properties": {
            "cod_imovel": "CAR-BI-2", "municipio": "Campinas",
            "feature_kind": "property_perimeter", "perimeter_area_ha": 5.0,
            "status_imovel": "PE",
        }},
    ]
    profiles = list(search_intent_api._aggregate_property_profiles(features).values())
    assert {profile["perimeter_area_ha"] for profile in profiles} == {113.6, 5.0}
    bi = search_intent_api._build_research_bi(
        profiles, source_total=2, perimeter_returned=2,
        complete=True, truncated=False, source="IBAMA CAR",
    )
    assert bi["area"]["available"] is True
    assert bi["area"]["measured_properties"] == 2
    assert {item["label"]: item["count"] for item in bi["area"]["distribution"]} == {
        "Até 10 ha": 1, "100–500 ha": 1,
    }


def test_bi_reports_area_measurement_even_when_no_properties_match():
    bi = search_intent_api._build_research_bi(
        [], source_total=10, perimeter_returned=0,
        complete=True, truncated=False, source="IBAMA CAR",
        area_calculation_applied=True,
    )
    assert bi["area"]["available"] is True
    assert bi["area"]["measured_properties"] == 0
    assert bi["area"]["distribution"] == []


def test_calculate_perimeter_area_ha_rejects_invalid_geometry():
    features = [{
        "geometry": {"type": "Polygon", "coordinates": []},
        "properties": {"cod_imovel": "CAR-AREA-2"},
    }]
    with pytest.raises(ValueError, match="vazia ou inválida"):
        search_intent_api._calculate_perimeter_area_ha(features)


def test_calculate_perimeter_area_ha_repairs_self_intersecting_polygon():
    # Polígono em formato de laço: anel autointersectado, comum em fontes
    # geoespaciais públicas. O reparo topológico deve produzir área positiva.
    bowtie = {
        "type": "Polygon",
        "coordinates": [[
            [-47.06, -22.91], [-47.04, -22.89], [-47.06, -22.89],
            [-47.04, -22.91], [-47.06, -22.91],
        ]],
    }
    areas = search_intent_api._calculate_perimeter_area_ha([{
        "geometry": bowtie,
        "properties": {"cod_imovel": "CAR-AREA-REPAIR"},
    }])
    assert areas["CAR-AREA-REPAIR"] > 0



def test_execute_search_filters_to_properties_with_declared_app_by_car_code(monkeypatch):
    from contextlib import contextmanager

    index_calls = []
    perimeter_calls = {}
    app_metadata = {
        "dataset_id": "sp_campinas_app_app",
        "file_name": "SP_Campinas_APP.gpkg",
        "dataset_type": "gpkg",
        "table_name": "car_sp_campinas_app_app",
        "source_name": "Consulta Pública CAR",
        "source_url": "https://consulta.car.gov.br/",
        "source_license": "Pendente de confirmação",
        "source_version": "dados-car-campinas-v1",
        "row_count": 2,
        "geometry_column": "the_geom",
        "geometry_type": "MULTIPOLYGON",
        "srs_id": 4326,
        "columns": [
            {"name": "cod_imovel", "type": "VARCHAR"},
            {"name": "municipio", "type": "VARCHAR"},
            {"name": "nom_tema", "type": "VARCHAR"},
            {"name": "the_geom", "type": "BLOB"},
        ],
    }

    class FakeCursor:
        def fetchall(self):
            return [(app_metadata,)]

    class FakeConnection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, *args): return FakeCursor()

    @contextmanager
    def fake_connect():
        yield FakeConnection()

    def fake_query_index(dataset_id, municipality, **kwargs):
        index_calls.append((dataset_id, municipality, kwargs["max_codes"]))
        return {
            "total_rows": 1,
            "distinct_codes": 1,
            "complete": True,
            "truncated": False,
            "profiles": [{
                "cod_imovel": "CAR-APP-1",
                "municipio": "Campinas",
                "feature_count": 1,
                "themes": ["APP"],
            }],
        }

    def fake_perimeters(municipality, **kwargs):
        perimeter_calls["property_codes"] = kwargs.get("property_codes")
        return {
            "features": [
                {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []},
                 "properties": {"cod_imovel": "CAR-APP-1", "municipio": "Campinas", "uf": "SP",
                                "feature_kind": "property_perimeter", "source_file": "IBAMA CAR"}},
                {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": []},
                 "properties": {"cod_imovel": "CAR-NO-APP", "municipio": "Campinas", "uf": "SP",
                                "feature_kind": "property_perimeter", "source_file": "IBAMA CAR"}},
            ],
            "number_matched": 2,
            "source": "IBAMA CAR",
            "has_more": False,
        }

    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    monkeypatch.setattr(search_intent_api, "connect", fake_connect)
    monkeypatch.setattr(search_intent_api, "query_app_theme_index", fake_query_index)
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_perimeters)
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("WFS fallback should not run")))

    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis com APP declarada em Campinas")
    )
    assert result["execution_status"] == "completed_with_limits"
    assert index_calls == [("sp_campinas_app_app", "Campinas", 10000)]
    assert perimeter_calls["property_codes"] == ["CAR-APP-1"]
    assert result["results"]["property_perimeter_query_scope"] == "declared_app_car_codes"
    assert result["results"]["property_code_filter_count"] == 1
    assert result["results"]["property_perimeter_total_matched"] == 2
    assert result["results"]["property_perimeter_returned_count"] == 2
    assert result["results"]["property_perimeter_filtered_count"] == 1
    assert result["results"]["thematic_geometry_deferred"] is True
    assert result["results"]["thematic_sources"][0]["geometry_deferred"] is True
    assert result["results"]["thematic_sources"][0]["geometries_returned"] == 0
    assert result["results"]["declared_app_filter"]["applied"] is True
    assert result["results"]["declared_app_filter"]["matched_car_codes_in_theme_layer"] == 1
    assert result["results"]["declared_app_filter"]["matched_car_codes_with_perimeter"] == 1
    assert result["results"]["declared_app_filter"]["app_codes_without_matching_perimeter"] == 0
    assert [profile["cod_imovel"] for profile in result["results"]["property_profiles"]] == ["CAR-APP-1"]
    assert result["results"]["property_profiles"][0]["themes"] == ["APP"]
    assert result["results"]["bi"]["source_total"] == 1
    assert result["results"]["bi"]["complete"] is True


def test_execute_search_fails_closed_when_declared_app_layer_is_incomplete(monkeypatch):
    from contextlib import contextmanager

    app_metadata = {
        "dataset_id": "sp_campinas_app_app", "file_name": "SP_Campinas_APP.gpkg",
        "dataset_type": "gpkg", "table_name": "car_sp_campinas_app_app",
        "row_count": 2, "geometry_column": "the_geom", "geometry_type": "MULTIPOLYGON",
        "srs_id": 4326,
        "columns": [{"name": "cod_imovel"}, {"name": "municipio"}, {"name": "the_geom"}],
    }

    class FakeCursor:
        def fetchall(self): return [(app_metadata,)]

    class FakeConnection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, *args): return FakeCursor()

    @contextmanager
    def fake_connect():
        yield FakeConnection()

    def incomplete_query(*_args, **_kwargs):
        return {"total_rows": 10, "distinct_codes": 2, "complete": False, "truncated": True, "profiles": []}

    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    monkeypatch.setattr(search_intent_api, "connect", fake_connect)
    monkeypatch.setattr(search_intent_api, "query_app_theme_index", incomplete_query)

    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis com APP declarada em Campinas")
    )
    assert result["execution_status"] == "app_declaration_source_incomplete"
    assert result["results"] is None



def test_property_themes_endpoint_returns_selected_car_geometry(monkeypatch):
    from app import search_intent_api as api

    metadata = {
        "dataset_id": "sp_campinas_app_app",
        "file_name": "SP_Campinas_APP.gpkg",
        "dataset_type": "gpkg",
        "geometry_column": "the_geom",
        "geometry_type": "MULTIPOLYGON",
        "srs_id": 4326,
        "columns": [
            {"name": "cod_imovel"}, {"name": "municipio"}, {"name": "nom_tema"},
            {"name": "num_area"}, {"name": "the_geom"},
        ],
    }

    class FakeCursor:
        def fetchall(self):
            return [(metadata,)]

    class FakeConnection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, *args): return FakeCursor()

    monkeypatch.setattr(api, "dsn_configured", lambda: True)
    monkeypatch.setattr(api, "connect", lambda: FakeConnection())
    calls = []

    def fake_query(dataset_id, **kwargs):
        calls.append((dataset_id, kwargs))
        return {
            "total": 1,
            "records": [{
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                "properties": {
                    "cod_imovel": "SP-3509502-ABCDEF",
                    "municipio": "Campinas",
                    "nom_tema": "APP de teste",
                    "num_area": 1.25,
                    "des_condic": "Aguardando análise",
                    "ind_status": "AT",
                },
            }],
        }

    monkeypatch.setattr(api, "query_features", fake_query)
    result = api.property_themes("SP-3509502-ABCDEF", limit=100, offset=0)

    assert calls[0][0] == "sp_campinas_app_app"
    assert calls[0][1]["filters"] == {"cod_imovel": "SP-3509502-ABCDEF"}
    assert calls[0][1]["include_geometry"] is True
    assert result["source_total"] == 1
    assert result["features"][0]["properties"]["declared_theme_area_ha"] == 1.25


def test_property_perimeters_viewport_endpoint_applies_bbox_and_car_codes(monkeypatch):
    calls = {}

    def fake_fetch(municipality, **kwargs):
        calls["municipality"] = municipality
        calls.update(kwargs)
        return {
            "features": [{
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                "properties": {"cod_imovel": "CAR-VIEW-1"},
            }],
            "number_returned": 1,
            "has_more": False,
            "source": "IBAMA ArcGIS",
        }

    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_fetch)
    result = search_intent_api.property_perimeters_viewport(
        search_intent_api.PropertyPerimeterViewportRequest(
            municipality="Campinas", property_codes=["CAR-VIEW-1"],
            bbox=(-47.2, -23.1, -46.8, -22.7), limit=500,
        )
    )
    assert calls["property_codes"] == ["CAR-VIEW-1"]
    assert calls["bbox"] == (-47.2, -23.1, -46.8, -22.7)
    assert calls["return_geometry"] is True
    assert calls["include_count"] is False
    assert calls["generalization_tolerance"] > 0
    assert result["geometry_generalization"]["display_only"] is True
    assert result["zoom"] == 10
    assert result["returned_count"] == 1
    assert result["features"][0]["properties"]["cod_imovel"] == "CAR-VIEW-1"


def test_property_perimeters_viewport_endpoint_rejects_invalid_bbox(monkeypatch):
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda _name: "SP")
    request = search_intent_api.PropertyPerimeterViewportRequest(
        municipality="Campinas", property_codes=["CAR-VIEW-1"],
        bbox=(-47.2, -23.1, -46.8, -22.7), limit=500,
    )
    request.bbox = (-47.2, -23.1, -181.0, -22.7)
    with pytest.raises(search_intent_api.HTTPException) as error:
        search_intent_api.property_perimeters_viewport(request)
    assert error.value.status_code == 422


def test_execute_search_applies_geometric_area_filter_end_to_end(monkeypatch):
    from contextlib import contextmanager

    class FakeCursor:
        def fetchall(self):
            return []

    class FakeConnection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, *_args): return FakeCursor()

    @contextmanager
    def fake_connect():
        yield FakeConnection()

    # Two complete, valid CAR perimeters: one above and one below 80 ha.
    large_polygon = {
        "type": "Polygon",
        "coordinates": [[
            [-47.06, -22.91], [-47.05, -22.91], [-47.05, -22.90],
            [-47.06, -22.90], [-47.06, -22.91],
        ]],
    }
    small_polygon = {
        "type": "Polygon",
        "coordinates": [[
            [-47.06, -22.91], [-47.057, -22.91], [-47.057, -22.907],
            [-47.06, -22.907], [-47.06, -22.91],
        ]],
    }
    requested = {}

    def fake_structured_plan(interpretation, _catalog):
        return {
            "source_selection": {
                "status": "ready_for_source_execution",
                "primary_sources": [{"source_id": "ibama_car_arcgis"}],
                "fallback_sources": [],
                "enrichment_sources": [],
                "decision_log": [],
            }
        }

    def fake_fetch(municipality, **kwargs):
        requested.update({"municipality": municipality, **kwargs})
        return {
            "features": [
                {"type": "Feature", "geometry": large_polygon,
                 "properties": {"cod_imovel": "CAR-LARGE", "municipio": "Campinas", "uf": "SP",
                                "status_imovel": "AT", "feature_kind": "property_perimeter"}},
                {"type": "Feature", "geometry": small_polygon,
                 "properties": {"cod_imovel": "CAR-SMALL", "municipio": "Campinas", "uf": "SP",
                                "status_imovel": "AT", "feature_kind": "property_perimeter"}},
            ],
            "number_matched": 2,
            "has_more": False,
            "source": "IBAMA CAR test",
        }

    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    monkeypatch.setattr(search_intent_api, "_structured_plan", fake_structured_plan)
    monkeypatch.setattr(search_intent_api, "connect", fake_connect)
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_fetch)
    monkeypatch.setattr(
        search_intent_api, "fetch_wfs_property_perimeters",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("WFS fallback should not run")),
    )

    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis com mais de 80 hectares em Campinas")
    )

    assert result["execution_status"] == "completed_with_limits"
    assert requested["return_geometry"] is True
    assert requested["status"] is None
    profiles = result["results"]["property_profiles"]
    assert [profile["cod_imovel"] for profile in profiles] == ["CAR-LARGE"]
    assert profiles[0]["perimeter_area_ha"] > 80
    assert result["results"]["property_perimeter_returned_count"] == 2
    assert result["results"]["property_perimeter_filtered_count"] == 1
    assert result["results"]["property_perimeter_complete"] is True
    assert result["results"]["bi"]["area"]["available"] is True
    assert result["results"]["bi"]["area"]["measured_properties"] == 1


def test_calculate_perimeter_area_ha_reports_malformed_geojson_without_sensitive_data():
    malformed = {
        "type": "MultiPolygon",
        "coordinates": [[[[1.0, 1.0], [2.0, 2.0]]]],
    }
    features = [{
        "type": "Feature",
        "properties": {"cod_imovel": "CAR-NAO-EXPOR"},
        "geometry": malformed,
    }]

    with pytest.raises(search_intent_api.AreaCalculationError) as error:
        search_intent_api._calculate_perimeter_area_ha(features)

    assert error.value.reason_code == "geometry_parse_failed"
    assert error.value.feature_index == 0
    assert "CAR-NAO-EXPOR" not in str(error.value)


def test_recover_malformed_perimeter_geometry_uses_exact_wfs_match(monkeypatch):
    feature = {"properties": {"cod_imovel": "CAR-EXACT-1"}, "geometry": {"type": "MultiPolygon", "coordinates": [[[[1,1],[2,2]]]]}}
    replacement = {"type": "Polygon", "coordinates": [[[0,0],[1,0],[1,1],[0,0]]]}
    def fake_fetch(municipality, **kwargs):
        assert municipality == "Campinas"
        assert kwargs["property_codes"] == ["CAR-EXACT-1"]
        return {"number_matched": 1, "features": [{"properties": {"cod_imovel": "CAR-EXACT-1"}, "geometry": replacement}]}
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", fake_fetch)
    assert search_intent_api._recover_malformed_perimeter_geometry(feature, "Campinas") == (replacement, "sicar_wfs_sp")


def test_recover_malformed_perimeter_geometry_rejects_non_exact_wfs_match(monkeypatch):
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("primary unavailable")))
    feature = {"properties": {"cod_imovel": "CAR-EXACT-1"}, "geometry": {"type": "MultiPolygon", "coordinates": [[[[1,1],[2,2]]]]}}
    replacement = {"type": "Polygon", "coordinates": [[[0,0],[1,0],[1,1],[0,0]]]}
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", lambda *a, **k: {
        "number_matched": 1, "features": [{"properties": {"cod_imovel": "CAR-OTHER"}, "geometry": replacement}]
    })
    with pytest.raises(ValueError):
        search_intent_api._recover_malformed_perimeter_geometry(feature, "Campinas")


def test_execute_search_reports_safe_stage_when_wfs_geometry_recovery_fails(monkeypatch):
    from contextlib import contextmanager

    class FakeCursor:
        def fetchall(self):
            return []

    class FakeConnection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, *_args): return FakeCursor()

    @contextmanager
    def fake_connect():
        yield FakeConnection()

    malformed = {
        "type": "MultiPolygon",
        "coordinates": [[[[1.0, 1.0], [2.0, 2.0]]]],
    }

    def fake_structured_plan(_interpretation, _catalog):
        return {
            "source_selection": {
                "status": "ready_for_source_execution",
                "primary_sources": [{"source_id": "ibama_car_arcgis"}],
                "fallback_sources": [],
                "enrichment_sources": [],
                "decision_log": [],
            }
        }

    def fake_fetch(_municipality, **_kwargs):
        return {
            "features": [{
                "type": "Feature",
                "geometry": malformed,
                "properties": {
                    "cod_imovel": "CAR-PRIVATE-TEST",
                    "municipio": "Campinas",
                    "uf": "SP",
                    "feature_kind": "property_perimeter",
                },
            }],
            "number_matched": 1,
            "has_more": False,
            "source": "IBAMA CAR test",
        }

    def fail_wfs(*_args, **_kwargs):
        raise RuntimeError("simulated WFS transport failure")

    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    monkeypatch.setattr(search_intent_api, "_structured_plan", fake_structured_plan)
    monkeypatch.setattr(search_intent_api, "connect", fake_connect)
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_fetch)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", fail_wfs)

    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis com mais de 80 hectares em Campinas")
    )

    assert result["execution_status"] == "area_calculation_failed"
    assert result["results"] is None
    assert result["area_calculation_diagnostic"] == {
        "reason_code": "recovery_failed",
        "stage": "geometry_recovery",
        "error_type": "RuntimeError",
        "primary_error_type": "ValueError",
        "fallback_error_type": "RuntimeError",
        "primary_reason_code": "geometry_parse_failed",
        "fallback_reason_code": "fallback_source_failed",
        "primary_cause_type": "ValueError",
        "primary_geometry_type": "MultiPolygon",
        "primary_coordinates_type": "list",
        "primary_parse_cause_type": "ValueError",
        "primary_parse_cause_reason": "ring_too_short",
    }
    assert "CAR-PRIVATE-TEST" not in str(result)


def test_safe_area_recovery_diagnostic_classifies_upstream_http_error():
    from urllib.error import HTTPError

    error = RuntimeError("Serviço público SICAR respondeu HTTP 503.")
    error.__cause__ = HTTPError("https://example.invalid", 503, "unavailable", {}, None)

    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        error, "geometry_recovery"
    )

    assert diagnostic == {
        "reason_code": "upstream_http_error",
        "stage": "geometry_recovery",
        "error_type": "RuntimeError",
        "upstream_status": 503,
    }
    assert "example.invalid" not in str(diagnostic)


def test_safe_area_recovery_diagnostic_classifies_transport_failure():
    from urllib.error import URLError

    error = RuntimeError("Serviço público SICAR indisponível ou sem resposta no prazo.")
    error.__cause__ = URLError("private transport detail")

    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        error, "geometry_recovery"
    )

    assert diagnostic["reason_code"] == "upstream_transport_error"
    assert diagnostic["stage"] == "geometry_recovery"
    assert "private transport detail" not in str(diagnostic)


def test_safe_area_recovery_diagnostic_reports_safe_transport_cause():
    import socket
    from urllib.error import URLError

    error = RuntimeError("Serviço público SICAR indisponível ou sem resposta no prazo.")
    error.__cause__ = URLError(socket.gaierror(-3, "private DNS detail"))

    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        error, "geometry_recovery"
    )

    assert diagnostic["reason_code"] == "upstream_transport_error"
    assert diagnostic["transport_reason_type"] == "gaierror"
    assert diagnostic["transport_errno"] == -3
    assert "private DNS detail" not in str(diagnostic)


def test_execute_search_batches_large_declared_app_code_sets(monkeypatch):
    from contextlib import contextmanager

    app_metadata = {
        "dataset_id": "sp_campinas_app_app",
        "file_name": "SP_Campinas_APP.gpkg",
        "dataset_type": "gpkg",
        "table_name": "car_sp_campinas_app_app",
        "source_name": "Consulta Pública CAR",
        "source_url": "https://consulta.car.gov.br/",
        "source_license": "Pendente de confirmação",
        "source_version": "dados-car-campinas-v1",
        "row_count": 1001,
        "geometry_column": "the_geom",
        "geometry_type": "MULTIPOLYGON",
        "srs_id": 4326,
        "columns": [
            {"name": "cod_imovel", "type": "VARCHAR"},
            {"name": "municipio", "type": "VARCHAR"},
            {"name": "nom_tema", "type": "VARCHAR"},
            {"name": "the_geom", "type": "BLOB"},
        ],
    }

    class FakeCursor:
        def fetchall(self):
            return [(app_metadata,)]

    class FakeConnection:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def execute(self, *args): return FakeCursor()

    @contextmanager
    def fake_connect():
        yield FakeConnection()

    codes = [f"CAR-APP-{index:04d}" for index in range(1001)]
    calls = []

    def fake_query_index(dataset_id, municipality, **kwargs):
        return {
            "total_rows": len(codes),
            "distinct_codes": len(codes),
            "complete": True,
            "truncated": False,
            "profiles": [{
                "cod_imovel": code, "municipio": "Campinas",
                "feature_count": 1, "themes": ["APP"],
            } for code in codes],
        }

    def fake_perimeters(municipality, **kwargs):
        batch_codes = kwargs.get("property_codes")
        calls.append(batch_codes)
        return {
            "features": [{
                "type": "Feature", "geometry": None,
                "properties": {"cod_imovel": code, "municipio": "Campinas", "uf": "SP",
                               "feature_kind": "property_perimeter", "source_file": "IBAMA CAR"},
            } for code in batch_codes],
            "number_matched": len(batch_codes),
            "source": "IBAMA CAR",
            "has_more": False,
        }

    monkeypatch.setattr(search_intent_api, "_catalog", lambda: {"available": True, "concepts": {}})
    monkeypatch.setattr(search_intent_api, "connect", fake_connect)
    monkeypatch.setattr(search_intent_api, "query_app_theme_index", fake_query_index)
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", fake_perimeters)
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(
        search_intent_api, "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("WFS fallback should not run")),
    )

    result = search_intent_api.execute_search(
        InterpretRequest(question="Encontre imóveis com APP declarada em Campinas")
    )

    assert result["execution_status"] == "completed_with_limits"
    assert [len(batch) for batch in calls] == [500, 500, 1]
    assert sum(len(batch) for batch in calls) == 1001
    assert len({code for batch in calls for code in batch}) == 1001
    assert result["results"]["property_perimeter_total_matched"] == 1001
    assert result["results"]["property_perimeter_returned_count"] == 1001
    assert result["results"]["property_perimeter_filtered_count"] == 1001
    assert result["results"]["declared_app_filter"]["matched_car_codes_with_perimeter"] == 1001
    assert result["results"]["bi"]["profiles_count"] == 1001
    assert result["results"]["bi"]["complete"] is True
