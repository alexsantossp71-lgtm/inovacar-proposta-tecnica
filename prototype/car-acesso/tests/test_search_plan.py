from app.search_intent_api import interpret_question
from app.search_plan import build_search_plan


_coverage_metadata_for_fixture = {
    "schema_version": "1.0.0", "scope": "municipality", "completeness": "complete",
    "municipality": {"name": "Campinas", "uf": "SP", "ibge_code": "3509502"},
    "boundary": {"provider": "IBGE", "source_id": "ibge_intramunicipal_boundaries_2022_sp",
        "url": "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/",
        "reference_year": 2022},
    "validation": {"status": "validated", "method": "spatial_overlay_review",
        "validated_at": "2026-12-15", "reviewed_by": "equipe-tecnica"},
}


def _municipality_source():
    return {
        "dataset_id": "campinas_car",
        "file_name": "SP_Campinas_CAR.csv",
        "coverage_metadata": _coverage_metadata_for_fixture,
        "source": "SICAR público",
        "layer": "sicar:sicar_imoveis_sp",
        "dataset_type": "vector",
        "row_count": 1200,
        "has_geometry": True,
        "geometry_type": "MULTIPOLYGON",
        "srs_id": 4674,
        "source_version": "2026-12",
        "captured_at": "2026-12-15",
        "source_license": "Dados públicos",
    }


def test_explicit_municipality_and_declared_status_become_typed_candidates():
    catalog = {
        "available": True,
        "concepts": {
            "municipality": {
                "available": True,
                "sources": [_municipality_source()],
                "definition": "Município",
                "caution": "Cobertura depende da fonte.",
            },
            "declared_status": {
                "available": True,
                "sources": [_municipality_source()],
                "definition": "Situação declarada no CAR",
                "caution": "Não certifica regularidade.",
            },
        },
    }
    interpretation = interpret_question("Encontre imóveis ativos em Campinas", catalog)
    plan = build_search_plan(interpretation)

    assert plan["schema_version"] == "1.0.0"
    assert plan["location"]["kind"] == "municipality"
    assert plan["location"]["name"] == "Campinas"
    assert plan["location"]["resolution"] == "explicit"
    assert {item["concept"] for item in plan["criteria"]} == {"municipality", "declared_status"}
    assert plan["execution"] == {"status": "ready", "executable": True}
    candidate = plan["source_candidates"][0]
    assert candidate["dataset_id"] == "campinas_car"
    assert candidate["dataset_type"] == "vector"
    assert candidate["row_count"] == 1200
    assert candidate["has_geometry"] is True
    assert candidate["geometry_type"] == "MULTIPOLYGON"
    assert candidate["srid"] == 4674
    assert candidate["source_version"] == "2026-12"
    assert candidate["captured_at"] == "2026-12-15"
    assert candidate["source_license"] == "Dados públicos"


def test_single_municipality_coverage_is_explicitly_marked_as_inferred():
    catalog = {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [
            {**_municipality_source(), "file_name": "SP_Campinas_HIDROGRAFIA.csv"}
        ]}},
    }
    interpretation = interpret_question("Quantas propriedades existem?", catalog)
    plan = build_search_plan(interpretation)

    assert plan["location"]["resolution"] == "inferred"
    assert plan["coverage"]["scope"] == "inferred_single_municipality"
    assert "não representa cobertura nacional" in plan["coverage"]["note"]
    assert plan["execution"]["executable"] is True


def test_area_in_hectares_uses_documented_geometric_measurement_method():
    catalog = {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [_municipality_source()]}},
    }
    interpretation = interpret_question("Encontre imóveis com mais de 80 hectares em Campinas", catalog)
    plan = build_search_plan(interpretation)
    area = next(item for item in plan["criteria"] if item["concept"] == "property_area")

    assert area["value"] == 80.0
    assert area["operator"] == "gt"
    assert area["unit"] == "ha"
    assert area["status"] == "candidate"
    assert area["method"] == "unioned_perimeter_geometry_epsg_6933"
    assert plan["execution"] == {"status": "ready", "executable": True}
    assert not any(item["concept"] == "property_area" for item in plan["ambiguities"])


def test_submunicipal_location_and_hydrography_do_not_become_executable_filters():
    catalog = {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [
            {**_municipality_source(), "file_name": "SP_Campinas_HIDROGRAFIA.csv"}
        ]}},
    }
    interpretation = interpret_question("Propriedades próximas de rios em Sousas", catalog)
    plan = build_search_plan(interpretation)

    assert plan["location"]["kind"] == "submunicipal_area"
    assert plan["location"]["name"] == "Sousas"
    assert plan["location"]["resolution"] == "unresolved"
    assert plan["location"]["parent_name"] == "Campinas"
    assert plan["coverage"]["scope"] == "inferred_single_municipality"
    assert plan["coverage"]["municipality"] == "Campinas"
    assert "Sousas" in plan["coverage"]["note"]
    assert plan["execution"]["executable"] is False
    assert any(item["code"] == "unresolved_location" for item in plan["ambiguities"])
    hydro = next(item for item in plan["criteria"] if item["concept"] == "distance_to_hydrography")
    assert hydro["status"] == "blocked"
    assert hydro["operator"] == "near"



def test_explicit_hydrography_distance_keeps_less_than_or_equal_operator():
    interpretation = interpret_question(
        "Encontre imóveis a até 500 metros dos rios",
        {"available": True, "concepts": {}},
    )
    plan = build_search_plan(interpretation)
    hydro = next(item for item in plan["criteria"] if item["concept"] == "distance_to_hydrography")

    assert hydro["value"] == "500.0"
    assert hydro["unit"] == "m"
    assert hydro["operator"] == "lte"
    assert hydro["status"] == "blocked"
    assert plan["execution"]["executable"] is False

def test_unrecognized_question_requests_clarification():
    interpretation = interpret_question(
        "Quero ver imóveis rurais",
        {"available": True, "concepts": {}},
    )
    plan = build_search_plan(interpretation)

    assert plan["location"] is None
    assert plan["execution"] == {"status": "needs_clarification", "executable": False}
    assert plan["confidence"] == 0.0


def test_interpret_endpoint_returns_structured_plan(monkeypatch):
    from app import search_intent_api as api

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [_municipality_source()]}},
    })
    response = api.interpret_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))

    assert response["structured_plan"]["location"]["name"] == "Campinas"
    assert response["structured_plan"]["execution"]["executable"] is True

def test_interpret_endpoint_keeps_structured_contract_when_catalog_is_unavailable(monkeypatch):
    from app import search_intent_api as api

    def unavailable_catalog():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(api, "_catalog", unavailable_catalog)
    response = api.interpret_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))

    assert response["execution_status"] == "catalog_unavailable"
    assert response["structured_plan"]["location"] is None
    assert response["structured_plan"]["execution"]["executable"] is False
    assert any(item["concept"] == "source_catalog" for item in response["structured_plan"]["ambiguities"])


def test_execute_endpoint_keeps_structured_contract_when_catalog_lookup_raises(monkeypatch):
    from app import search_intent_api as api

    def unavailable_catalog():
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(api, "_catalog", unavailable_catalog)
    response = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))

    assert response["execution_status"] == "search_failed"
    assert response["results"] is None
    assert response["structured_plan"]["execution"]["executable"] is False
    assert any(item["concept"] == "search_execution" for item in response["structured_plan"]["ambiguities"])



def test_search_plan_assigns_declared_app_join_method():
    from app.search_plan import build_search_plan

    result = build_search_plan({
        "question": "imóveis com APP declarada em Campinas",
        "criteria": [
            {"concept": "municipality", "value": "Campinas", "status": "candidate"},
            {"concept": "declared_app_presence", "value": True, "operator": "=", "status": "candidate"},
        ],
        "unsupported_criteria": [],
        "executable": True,
    })
    app = next(item for item in result["criteria"] if item["concept"] == "declared_app_presence")
    assert app["method"] == "car_declared_theme_join"
    assert app["status"] == "candidate"


def test_configured_campinas_default_is_distinguished_from_explicit_location():
    interpretation = interpret_question(
        "Quantas propriedades têm mais de 100 hectares?",
        {"available": True, "concepts": {}},
    )
    plan = build_search_plan(interpretation)

    assert plan["location"]["name"] == "Campinas"
    assert plan["location"]["resolution"] == "default"
    assert plan["coverage"]["scope"] == "requested_location"
    assert "não representa cobertura nacional" in plan["coverage"]["note"]
    assert plan["execution"]["executable"] is True
