from app.source_orchestration import build_source_registry, select_sources_for_plan


def _dataset(dataset_id, file_name, *, fields=None, geometry=True, coverage_metadata=None):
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
        "coverage_metadata": coverage_metadata,
    }


def _coverage(municipality="Campinas", ibge_code="3509502"):
    return {
        "schema_version": "1.0.0", "scope": "municipality", "completeness": "complete",
        "municipality": {"name": municipality, "uf": "SP", "ibge_code": ibge_code},
        "boundary": {
            "provider": "IBGE",
            "source_id": "ibge_intramunicipal_boundaries_2022_sp",
            "url": "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/",
            "reference_year": 2022,
        },
        "validation": {
            "status": "validated", "method": "spatial_overlay_review",
            "validated_at": "2026-12-15", "reviewed_by": "equipe-tecnica",
        },
    }


def test_registry_contains_configured_primary_and_conditional_fallback_adapters():
    registry = build_source_registry([])

    adapters = {item["source_id"]: item for item in registry["remote_adapters"]}
    assert adapters["ibama_car_arcgis"]["availability"] == "configured"
    assert adapters["ibama_car_arcgis"]["priority"] > adapters["sicar_wfs_sp"]["priority"]
    assert adapters["ibama_car_arcgis"]["coverage"]["all_ufs_individually_validated"] is False
    assert adapters["sicar_wfs_sp"]["coverage"]["published_ufs"] == ["SP"]
    assert adapters["sicar_wfs_sp"]["fallback_for"] == "ibama_car_arcgis"


def test_registry_never_uses_filename_as_coverage_evidence():
    registry = build_source_registry([
        _dataset("sp_campinas_hidrografia", "SP_Campinas_HIDROGRAFIA.gpkg"),
        _dataset("opaque_layer", "layer_without_coverage.gpkg"),
    ])
    datasets = {item["source_id"]: item for item in registry["registered_datasets"]}
    assert datasets["sp_campinas_hidrografia"]["themes"] == ["hydrography"]
    assert datasets["sp_campinas_hidrografia"]["coverage_candidate"] is None
    assert datasets["sp_campinas_hidrografia"]["coverage_metadata_status"] == "missing"
    assert datasets["opaque_layer"]["coverage_candidate"] is None
    assert registry["administrative_boundary_sources"][0]["availability"] == "published_not_ingested"
    assert registry["source_count"] == 8
    assert registry["environmental_reference_source_count"] == 3


def test_registry_accepts_explicit_validated_official_coverage():
    registry = build_source_registry([
        _dataset("sp_campinas_hidrografia", "SP_Campinas_HIDROGRAFIA.gpkg", coverage_metadata=_coverage()),
    ])
    item = registry["registered_datasets"][0]
    assert item["coverage_metadata_status"] == "validated"
    assert item["coverage_candidate"]["municipality"] == "Campinas"
    assert item["coverage_candidate"]["evidence"] == "explicit_official_boundary_validation"
    assert item["coverage_candidate"]["boundary_reference_year"] == 2022


def test_registry_rejects_incomplete_coverage_metadata():
    metadata = _coverage()
    metadata["completeness"] = "unknown"
    registry = build_source_registry([
        _dataset("sp_campinas_hidrografia", "SP_Campinas_HIDROGRAFIA.gpkg", coverage_metadata=metadata),
    ])
    item = registry["registered_datasets"][0]
    assert item["coverage_candidate"] is None
    assert item["coverage_metadata_status"] == "provided_but_unverified"


def test_municipal_search_selects_primary_perimeter_and_conditional_fallback():
    registry = build_source_registry([
        _dataset("sp_campinas_app", "SP_Campinas_APP.gpkg", coverage_metadata=_coverage()),
        _dataset("sp_campinas_reserva_legal", "SP_Campinas_RESERVA_LEGAL.gpkg", coverage_metadata=_coverage()),
        _dataset("sp_santos_app", "SP_Santos_APP.gpkg", coverage_metadata=_coverage("Santos", "3548500")),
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
        _dataset("sp_campinas_hidrografia", "SP_Campinas_HIDROGRAFIA.gpkg", coverage_metadata=_coverage()),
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



def test_declared_app_filter_selects_theme_layer_without_claiming_complete_boundary_coverage():
    registry = build_source_registry([
        _dataset(
            "sp_campinas_app_app",
            "SP_Campinas_APP.gpkg",
            fields=["cod_imovel", "municipio", "nom_tema"],
            coverage_metadata=None,
        )
    ])
    plan = {
        "location": {"kind": "municipality", "name": "Campinas", "resolution": "explicit"},
        "criteria": [
            {"concept": "municipality", "status": "candidate", "value": "Campinas"},
            {"concept": "declared_app_presence", "status": "candidate", "value": True},
        ],
        "coverage": {"scope": "requested_location", "municipality": "Campinas", "note": "Explicit"},
    }
    selected = select_sources_for_plan(plan, registry)
    app_source = next(item for item in selected["enrichment_sources"] if item["source_id"] == "sp_campinas_app_app")
    assert app_source["role"] == "declared_theme_filter"
    assert app_source["method"] == "municipality_attribute_and_car_code_join"
    assert app_source["coverage_evidence"] == "municipality_attribute_filter_only"


def _ibge_district_dataset(dataset_id="ibge_sp_districts_2022"):
    dataset = _dataset(
        dataset_id,
        "SP_distritos_CD2022.gpkg",
        fields=["CD_MUN", "CD_DIST", "NM_DIST"],
    )
    dataset.update({
        "source_name": "IBGE · Malha de Distritos · Censo Demográfico 2022",
        "source_version": "Censo Demográfico 2022 · malha distrital por UF · SP",
        "source_url": "https://example.invalid/SP_distritos_CD2022.gpkg",
        "row_count": 1160,
        "srs_id": 4674,
    })
    return dataset


def test_registry_reports_ibge_district_layer_as_registered_when_present_in_postgis():
    registry = build_source_registry([_ibge_district_dataset()])

    source = registry["administrative_boundary_sources"][0]
    assert source["availability"] == "registered_in_postgis"
    assert source["registered_dataset_id"] == "ibge_sp_districts_2022"
    assert source["registered_row_count"] == 1160
    assert source["registered_srid"] == 4674
    assert "não validação dos limites" in source["limitations"][0]
    assert any("registrada no PostGIS" in notice for notice in registry["notices"])


def test_registry_flags_multiple_ibge_district_layers_as_ambiguous():
    registry = build_source_registry([
        _ibge_district_dataset("ibge_sp_districts_2022_a"),
        _ibge_district_dataset("ibge_sp_districts_2022_b"),
    ])

    source = registry["administrative_boundary_sources"][0]
    assert source["availability"] == "ambiguous_multiple_registered_layers"
    assert source["registered_dataset_id"] is None
    assert any("múltiplas camadas" in notice for notice in registry["notices"])


def test_registry_catalogs_public_environmental_sources_without_claiming_ingestion():
    registry = build_source_registry([])
    sources = {item["source_id"]: item for item in registry["environmental_reference_sources"]}

    sicar = sources["sicar_public_environmental_themes"]
    assert sicar["availability"] == "public_catalog_available_not_ingested"
    assert {"app", "legal_reserve", "native_vegetation"}.issubset(set(sicar["themes"]))
    assert any("declaradas" in limitation for limitation in sicar["limitations"])
    assert sicar["geoservices_catalog_url"] == "https://consulta.car.gov.br/geoservices"

    mapbiomas = sources["mapbiomas_land_cover_collection_11"]
    assert mapbiomas["availability"] == "public_catalog_available_not_ingested"
    assert mapbiomas["reference_year"] == 2025
    assert mapbiomas["nominal_resolution_m"] == 30
    assert mapbiomas["asset_id"].startswith("projects/mapbiomas-public/")
    assert "{year}" in mapbiomas["annual_geotiff_url_template"]
    assert mapbiomas["public_geotiff_available_without_gee_account"] is True
    assert mapbiomas["access_mode"] == "public_annual_geotiff_or_google_earth_engine_asset"
    assert any("não equivale" in limitation for limitation in mapbiomas["limitations"])

    municipal_stats = sources["mapbiomas_municipal_statistics_collection_11"]
    assert municipal_stats["availability"] == "public_catalog_listed_download_action_unresolved"
    assert municipal_stats["catalog_listing"] == "Biomas, Estados e Municípios · Cobertura 30m · Coleção 11"
    assert municipal_stats["source_license"] == "CC BY 4.0 · atribuição obrigatória"
    assert municipal_stats["access_mode"] == "official_statistics_catalog_ui_download_pending_direct_asset_resolution"
    assert municipal_stats["spatial_level"] == "municipality"
    assert municipal_stats["unit"] == "ha"
    assert "municipal_land_cover_statistics" in municipal_stats["capabilities"]
