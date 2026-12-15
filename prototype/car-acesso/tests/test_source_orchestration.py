from app.source_orchestration import build_source_registry, select_sources_for_plan


def _dataset(dataset_id, file_name, *, fields=None, geometry=True):
    return {
        "dataset_id": dataset_id,
        "file_name": file_name,
        "source_name": "Prefeitura de Campinas",
        "source_url": "https://example.invalid/dataset",
        "source_license": "Dados públicos",
        "source_version": "2026",
        "captured_at": "2026-12-15T00:00:00",
        "row_count": 100,
        "dataset_type": "gpkg",
        "geometry_column": "geom" if geometry else None,
        "geometry_type": "MULTIPOLYGON" if geometry else None,
        "srs_id": 4674 if geometry else None,
        "columns": [{"name": field, "type": "VARCHAR"} for field in (fields or ["cod_imovel", "municipio"])],
    }


def test_registry_contains_configured_primary_and_conditional_fallback_adapters():
    registry = build_source_registry([])

    adapters = {item["source_id"]: item for item in registry["remote_adapters"]}
    assert adapters["ibama_car_arcgis"]["availability"] == "configured"
    assert adapters["ibama_car_arcgis"]["priority"] > adapters["sicar_wfs_sp"]["priority"]
    assert adapters["ibama_car_arcgis"]["coverage"]["all_ufs_individually_validated"] is False
    assert adapters["sicar_wfs_sp"]["coverage"]["published_ufs"] == ["SP"]
    assert adapters["sicar_wfs_sp"]["fallback_for"] == "ibama_car_arcgis"


def test_registry_uses_registered_metadata_and_only_infers_filename_coverage_as_a_hint():
    registry = build_source_registry([
        _dataset("sp_campinas_hidrografia", "SP_Campinas_HIDROGRAFIA.gpkg"),
        _dataset("opaque_layer", "layer_without_coverage.gpkg"),
    ])
    datasets = {item["source_id"]: item for item in registry["registered_datasets"]}

    hydro = datasets["sp_campinas_hidrografia"]
    assert hydro["themes"] == ["hydrography"]
    assert hydro["coverage_candidate"]["municipality"] == "Campinas"
    assert hydro["coverage_candidate"]["evidence"] == "filename_convention"
    assert "não prova completude geográfica" in registry["notices"][1]
    assert datasets["opaque_layer"]["coverage_candidate"] is None


def test_municipal_search_selects_primary_perimeter_and_conditional_fallback():
    registry = build_source_registry([
        _dataset("sp_campinas_app", "SP_Campinas_APP.gpkg"),
        _dataset("sp_campinas_reserva_legal", "SP_Campinas_RESERVA_LEGAL.gpkg"),
        _dataset("sp_santos_app", "SP_Santos_APP.gpkg"),
    ])
    plan = {
        "location": {"kind": "municipality", "name": "Campinas", "resolution": "explicit"},
        "criteria": [{"concept": "municipality", "status": "candidate", "value": "Campinas"}],
        "coverage": {"scope": "requested_location", "municipality": "Campinas", "note": "Explicit"},
    }

    selected = select_sources_for_plan(plan, registry)

    assert selected["status"] == "ready_for_source_execution"
    assert selected["execution_started"] is False
    assert selected["primary_sources"][0]["source_id"] == "ibama_car_arcgis"
    assert selected["fallback_sources"][0]["source_id"] == "sicar_wfs_sp"
    assert selected["fallback_sources"][0]["condition"] == "resolved_uf == 'SP' and primary_source_failed_or_empty"
    assert {item["source_id"] for item in selected["enrichment_sources"]} == {
        "sp_campinas_app", "sp_campinas_reserva_legal"
    }
    assert all(item["source_id"] != "sp_santos_app" for item in selected["enrichment_sources"])


def test_blocked_hydrography_criterion_finds_layer_but_does_not_enable_the_method():
    registry = build_source_registry([
        _dataset("sp_campinas_hidrografia", "SP_Campinas_HIDROGRAFIA.gpkg"),
    ])
    plan = {
        "location": {"kind": "municipality", "name": "Campinas", "resolution": "explicit"},
        "criteria": [{
            "concept": "distance_to_hydrography",
            "value": "500.0",
            "unit": "m",
            "status": "blocked",
            "explanation": "Método de distância ainda não validado.",
        }],
        "coverage": {"scope": "requested_location", "municipality": "Campinas", "note": "Explicit"},
    }

    selected = select_sources_for_plan(plan, registry)

    assert selected["status"] == "partial"
    assert selected["supporting_candidates"][0]["source_id"] == "sp_campinas_hidrografia"
    assert selected["supporting_candidates"][0]["selection_status"] == "method_pending"
    assert selected["blocked_criteria"][0]["candidate_sources"] == ["sp_campinas_hidrografia"]


def test_unresolved_submunicipal_location_does_not_select_municipal_perimeter_for_execution():
    registry = build_source_registry([
        _dataset("sp_campinas_hidrografia", "SP_Campinas_HIDROGRAFIA.gpkg"),
    ])
    plan = {
        "location": {
            "kind": "submunicipal_area",
            "name": "Sousas",
            "parent_name": "Campinas",
            "resolution": "unresolved",
        },
        "criteria": [{"concept": "distance_to_hydrography", "status": "blocked", "value": None, "unit": "m"}],
        "coverage": {"scope": "inferred_single_municipality", "municipality": "Campinas", "note": "Sousas boundary unavailable"},
    }

    selected = select_sources_for_plan(plan, registry)

    assert selected["status"] == "blocked"
    assert selected["primary_sources"] == []
    assert selected["fallback_sources"] == []
    assert selected["enrichment_sources"] == []
    assert any("localidade não foi resolvida" in item for item in selected["decision_log"])

def test_interpret_endpoint_embeds_ranked_source_selection_without_calling_sources(monkeypatch):
    from app import search_intent_api as api

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": True,
        "concepts": {
            "municipality": {
                "available": True,
                "sources": [{
                    "dataset_id": "sp_campinas_car",
                    "file_name": "SP_Campinas_CAR.csv",
                }],
            },
        },
    })

    response = api.interpret_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    selection = response["structured_plan"]["source_selection"]

    assert selection["status"] == "ready_for_source_execution"
    assert selection["execution_started"] is False
    assert selection["primary_sources"][0]["source_id"] == "ibama_car_arcgis"
    assert selection["fallback_sources"][0]["source_id"] == "sicar_wfs_sp"


def test_source_selection_is_blocked_when_semantic_catalog_is_unavailable(monkeypatch):
    from app import search_intent_api as api

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": False,
        "concepts": {},
    })

    response = api.interpret_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    selection = response["structured_plan"]["source_selection"]

    assert selection["status"] == "blocked_by_catalog"
    assert selection["primary_sources"]
    assert selection["execution_started"] is False
    assert any("metadados locais" in item for item in selection["decision_log"])
