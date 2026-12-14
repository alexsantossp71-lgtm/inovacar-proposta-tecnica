from app.search_intent_api import interpret_question


def test_property_area_is_not_confused_with_theme_area():
    result = interpret_question(
        "Encontre imóveis com mais de 80 hectares em Campinas",
        {"available": True, "concepts": {"municipality": {"available": True, "sources": [{"dataset_id": "sicar_wfs_sp"}], "definition": "Município", "caution": "Cobertura SP"}}},
    )

    assert result["criteria"][0]["concept"] == "municipality"
    area_criterion = next(item for item in result["criteria"] if item["concept"] == "property_area")
    assert area_criterion["value"] == 80.0
    assert area_criterion["operator"] == ">"
    assert result["executable"] is True


def test_hydrography_distance_requires_property_perimeter():
    result = interpret_question(
        "Mostre imóveis a até 500 metros de cursos d'água",
        {"available": True, "concepts": {}},
    )

    assert result["executable"] is False
    assert any(
        item["concept"] == "distance_to_hydrography"
        for item in result["unsupported_criteria"]
    )


def test_declared_status_is_only_a_candidate_when_catalog_has_source():
    source = {"dataset_id": "verified", "file_name": "status.csv"}
    result = interpret_question(
        "Quero imóveis com situação ativa",
        {
            "available": True,
            "concepts": {
                "declared_status": {
                    "available": True,
                    "sources": [source],
                    "definition": "Situação declarada no CAR",
                    "caution": "Não é certificação de regularidade",
                }
            },
        },
    )

    assert result["criteria"][0]["concept"] == "declared_status"
    assert result["criteria"][0]["status"] == "candidate"
    assert result["criteria"][0]["sources"] == [source]
    assert result["executable"] is False


def test_municipality_is_a_candidate_when_source_exists():
    source = {"dataset_id": "campinas", "file_name": "cadastro.csv"}
    result = interpret_question(
        "Encontre imóveis em Campinas",
        {
            "available": True,
            "concepts": {
                "municipality": {
                    "available": True,
                    "sources": [source],
                    "definition": "Município informado na origem",
                    "caution": "Cobertura depende da fonte",
                }
            },
        },
    )

    assert result["criteria"][0]["concept"] == "municipality"
    assert result["criteria"][0]["value"].casefold() == "campinas"
    assert result["executable"] is True


def test_status_is_not_executable_until_a_validated_executor_exists():
    result = interpret_question(
        "Quero imóveis com situação ativa",
        {
            "available": True,
            "concepts": {
                "declared_status": {
                    "available": True,
                    "sources": [{"dataset_id": "status"}],
                    "definition": "Situação declarada",
                    "caution": "Não certifica regularidade",
                }
            },
        },
    )

    assert result["criteria"][0]["concept"] == "declared_status"
    assert result["executable"] is False


def test_status_filter_requires_a_specific_declared_status():
    catalog = {
        "available": True,
        "concepts": {"declared_status": {"available": True, "sources": [{"dataset_id": "themes"}], "definition": "Situação declarada", "caution": "Não certifica regularidade"}},
    }
    result = interpret_question("Encontre imóveis ativos em Campinas", catalog)
    assert result["executable"] is True
    assert any(item["concept"] == "declared_status" and item["value"] == "AT" for item in result["criteria"])
    assert any(item["concept"] == "municipality" for item in result["criteria"])

def test_property_profiles_group_thematic_records_by_car_code():
    from app.search_intent_api import _aggregate_property_profiles
    features = [
        {"properties": {"cod_imovel": "CAR-1", "municipio": "Campinas", "theme": "APP", "source_file": "app.gpkg"}},
        {"properties": {"cod_imovel": "CAR-1", "municipio": "Campinas", "theme": "Reserva Legal", "source_file": "rl.gpkg"}},
        {"properties": {"cod_imovel": "CAR-2", "municipio": "Campinas", "theme": "APP", "source_file": "app.gpkg"}},
    ]
    profiles = _aggregate_property_profiles(features)
    assert set(profiles) == {"CAR-1", "CAR-2"}
    assert profiles["CAR-1"]["themes"] == ["APP", "Reserva Legal"]
    assert profiles["CAR-1"]["thematic_feature_count"] == 2
    assert profiles["CAR-1"]["sources"] == ["app.gpkg", "rl.gpkg"]

def test_plural_status_terms_are_understood():
    result = interpret_question("Encontre imóveis ativos em Campinas", {"available": True, "concepts": {"declared_status": {"available": True, "sources": [{"dataset_id": "themes"}], "definition": "Situação declarada", "caution": "Declaratória"}}})
    assert any(item["concept"] == "declared_status" and item["value"] == "AT" for item in result["criteria"])
    assert any(item["concept"] == "municipality" and item["value"].casefold() == "campinas" for item in result["criteria"])


def test_missing_location_uses_single_municipality_covered_by_local_data():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv"}
    result = interpret_question(
        "Quantas propriedades existem?",
        {"available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}},
    )
    municipality = next(item for item in result["criteria"] if item["concept"] == "municipality")
    assert municipality["value"] == "Campinas"
    assert municipality["status"] == "inferred_scope"
    assert result["executable"] is True


def test_neighborhood_is_not_mistaken_for_municipality_and_is_blocked_without_boundary():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv"}
    result = interpret_question(
        "Propriedades próximas de rios em Sousas",
        {"available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}},
    )
    assert any(item["concept"] == "municipality" and item["value"] == "Campinas" for item in result["criteria"])
    assert any(item["concept"] == "neighborhood_scope" and item["requested_value"] == "Sousas" for item in result["unsupported_criteria"])
    assert result["executable"] is False


def test_near_rivers_phrase_with_feminine_plural_is_recognized():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv"}
    result = interpret_question(
        "Propriedades próximas de rios",
        {"available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}},
    )
    assert any(item["concept"] == "distance_to_hydrography" for item in result["unsupported_criteria"])
    assert any(item["concept"] == "municipality" and item["value"] == "Campinas" for item in result["criteria"])



def test_server_bi_uses_loaded_profiles_as_explicit_denominator():
    from app.search_intent_api import _build_research_bi

    profiles = [
        {"cod_imovel": "CAR-1", "municipio": "Campinas", "declared_status": "AT"},
        {"cod_imovel": "CAR-2", "municipio": "Campinas", "declared_status": "PE"},
        {"cod_imovel": "CAR-3", "municipio": "Valinhos", "declared_status": None},
    ]
    bi = _build_research_bi(
        profiles,
        source_total=120,
        perimeter_returned=3,
        complete=False,
        truncated=False,
        source="IBAMA test",
    )

    assert bi["scope"] == "returned_subset"
    assert bi["complete"] is False
    assert bi["source_total"] == 120
    assert bi["profiles_count"] == 3
    assert bi["denominator"] == 3
    assert {item["label"]: item["count"] for item in bi["status_distribution"]} == {
        "AT": 1, "PE": 1, "Não informada": 1
    }
    assert bi["area"]["available"] is False
    assert bi["area"]["unit"] == "not_verified"


def test_server_bi_marks_complete_only_when_source_set_is_complete():
    from app.search_intent_api import _build_research_bi

    bi = _build_research_bi(
        [{"cod_imovel": "CAR-1", "municipio": "Campinas", "declared_status": "AT"}],
        source_total=1,
        perimeter_returned=1,
        complete=True,
        truncated=False,
        source="IBAMA test",
    )
    assert bi["scope"] == "complete_result_set"
    assert bi["complete"] is True
    assert bi["denominator"] == 1
