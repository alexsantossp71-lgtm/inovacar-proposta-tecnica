from app.search_intent_api import interpret_question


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


def test_property_area_is_not_confused_with_theme_area():
    result = interpret_question(
        "Encontre imóveis com mais de 80 hectares em Campinas",
        {"available": True, "concepts": {"municipality": {"available": True, "sources": [{"dataset_id": "sicar_wfs_sp"}], "definition": "Município", "caution": "Cobertura SP"}}},
    )

    assert result["criteria"][0]["concept"] == "municipality"
    area_criterion = next(item for item in result["criteria"] if item["concept"] == "property_area")
    assert area_criterion["value"] == 80.0
    assert area_criterion["unit"] == "ha"
    assert area_criterion["field"] == "perimeter_area_ha"
    assert area_criterion["measurement_method"] == "unioned_perimeter_geometry_epsg_6933"
    assert "não a área documental declarada no SICAR" in area_criterion["caution"]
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


def test_missing_location_does_not_infer_municipality_from_filename_only():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv"}
    result = interpret_question("Quantas propriedades existem?", {
        "available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}
    })
    assert not any(item["concept"] == "municipality" for item in result["criteria"])


def test_missing_location_uses_single_municipality_covered_by_local_data():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv", "coverage_metadata": _coverage()}
    result = interpret_question(
        "Quantas propriedades existem?",
        {"available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}},
    )
    municipality = next(item for item in result["criteria"] if item["concept"] == "municipality")
    assert municipality["value"] == "Campinas"
    assert municipality["status"] == "inferred_scope"
    assert result["executable"] is True


def test_neighborhood_is_not_mistaken_for_municipality_and_is_blocked_without_boundary():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv", "coverage_metadata": _coverage()}
    result = interpret_question(
        "Propriedades próximas de rios em Sousas",
        {"available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}},
    )
    assert any(item["concept"] == "municipality" and item["value"] == "Campinas" for item in result["criteria"])
    assert any(item["concept"] == "neighborhood_scope" and item["requested_value"] == "Sousas" for item in result["unsupported_criteria"])
    assert result["executable"] is False


def test_all_ibge_campinas_district_names_are_recognized_but_blocked():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv", "coverage_metadata": _coverage()}
    catalog = {"available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}}
    examples = {
        "Barão Geraldo": "Barão Geraldo",
        "Joaquim Egídio": "Joaquim Egídio",
        "Nova Aparecida": "Nova Aparecida",
        "Sousas": "Sousas",
        "Souzas": "Sousas",
        "Ouro Verde": "Ouro Verde",
        "Campo Grande": "Campo Grande",
    }
    for phrase, canonical in examples.items():
        result = interpret_question(f"Encontre imóveis no distrito de {phrase}", catalog)
        blocked = next(item for item in result["unsupported_criteria"] if item["concept"] == "neighborhood_scope")
        assert blocked["requested_value"] == canonical
        assert result["executable"] is False
        assert any(item["concept"] == "municipality" and item["value"] == "Campinas" for item in result["criteria"])


def test_district_scope_recognizes_common_phrasings_without_de():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv", "coverage_metadata": _coverage()}
    catalog = {"available": True, "concepts": {"municipality": {"available": True, "sources": [source]}}}
    for phrase, expected in [
        ("bairro Barão Geraldo", "Barão Geraldo"),
        ("distrito Sousas", "Sousas"),
        ("em Campo Grande", "Campo Grande"),
        ("no bairro de Ouro Verde", "Ouro Verde"),
    ]:
        result = interpret_question(f"Encontre imóveis em {phrase}", catalog)
        blocked = next(item for item in result["unsupported_criteria"] if item["concept"] == "neighborhood_scope")
        assert blocked["requested_value"] == expected
        assert result["executable"] is False


def test_near_rivers_phrase_with_feminine_plural_is_recognized():
    source = {"dataset_id": "campinas_hydro", "file_name": "SP_Campinas_HIDROGRAFIA.csv", "coverage_metadata": _coverage()}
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
    assert bi["area"]["unit"] == "ha"
    assert bi["area"]["measured_properties"] == 0
    assert bi["area"]["distribution"] == []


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


def test_execute_search_paginates_all_perimeters_before_building_bi(monkeypatch):
    from app import search_intent_api as api

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, *_args, **_kwargs):
            return self

        def fetchall(self):
            return []

    calls = []

    def fake_fetch(_municipality, *, uf, status, limit, offset, timeout, return_geometry=True):
        calls.append((uf, status, limit, offset))
        total = 2001
        count = min(limit, total - offset)
        features = [{
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": []},
            "properties": {
                "cod_imovel": f"CAR-{index}",
                "municipio": "Campinas",
                "uf": "SP",
                "status_imovel": "AT",
                "feature_kind": "property_perimeter",
                "source_file": "IBAMA test",
                "declared_area_unit": "not_verified",
            },
        } for index in range(offset, offset + count)]
        return {
            "features": features,
            "number_matched": total,
            "has_more": offset + count < total,
            "source": "IBAMA test",
        }

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [
            {"dataset_id": "campinas", "file_name": "SP_Campinas_CAR.csv"}
        ]}},
    })
    monkeypatch.setattr(api, "connect", lambda: FakeConnection())
    monkeypatch.setattr(api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(api, "fetch_arcgis_property_perimeters", fake_fetch)

    result = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    payload = result["results"]

    assert calls == [("SP", None, 2000, 0), ("SP", None, 2000, 2000)]
    assert payload["property_perimeter_total_matched"] == 2001
    assert payload["property_perimeter_returned_count"] == 2001
    assert payload["property_perimeter_complete"] is True
    assert payload["bi"]["complete"] is True
    assert payload["bi"]["profiles_count"] == 2001
    assert payload["bi"]["status_distribution"] == [
        {"label": "AT", "count": 2001, "denominator": 2001}
    ]


def test_execute_search_returns_valid_empty_result_when_source_count_is_zero(monkeypatch):
    from app import search_intent_api as api

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, *_args, **_kwargs):
            return self

        def fetchall(self):
            return []

    monkeypatch.setattr(api, "_catalog", lambda: {
        "available": True,
        "concepts": {"municipality": {"available": True, "sources": [
            {"dataset_id": "campinas", "file_name": "SP_Campinas_CAR.csv"}
        ]}},
    })
    monkeypatch.setattr(api, "connect", lambda: FakeConnection())
    monkeypatch.setattr(api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(api, "fetch_arcgis_property_perimeters", lambda *args, **kwargs: {
        "features": [], "number_matched": 0, "has_more": False, "source": "IBAMA test"
    })

    result = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    assert result["execution_status"] == "completed_with_limits"
    assert result["results"]["distinct_property_codes"] == 0
    assert result["results"]["bi"]["complete"] is True
    assert result["results"]["bi"]["denominator"] == 0



def test_interpret_question_recognizes_declared_app_as_car_declaration_not_legal_validation():
    from app.search_intent_api import interpret_question

    result = interpret_question(
        "Encontre imóveis com APP declarada em Campinas",
        {"available": True, "concepts": {}},
    )
    criterion = next(item for item in result["criteria"] if item["concept"] == "declared_app_presence")
    assert criterion["value"] is True
    assert result["executable"] is True
    assert "Não comprova APP legal integral" in criterion["caution"]


def test_area_language_supports_inclusive_minimum_and_maximum():
    catalog = {"available": True, "concepts": {"municipality": {"available": True, "sources": [{"dataset_id": "car"}]}}}
    minimum = interpret_question("Encontre imóveis com pelo menos 100 hectares em Campinas", catalog)
    maximum = interpret_question("Encontre imóveis com até 100 hectares em Campinas", catalog)
    assert next(item for item in minimum["criteria"] if item["concept"] == "property_area")["operator"] == "gte"
    assert next(item for item in maximum["criteria"] if item["concept"] == "property_area")["operator"] == "lte"
    assert minimum["executable"] is True
    assert maximum["executable"] is True


def test_area_language_keeps_strict_comparisons_distinct_from_inclusive():
    catalog = {"available": True, "concepts": {"municipality": {"available": True, "sources": [{"dataset_id": "car"}]}}}
    greater = interpret_question("Imóveis com mais de 100 hectares em Campinas", catalog)
    less = interpret_question("Imóveis com menos de 100 hectares em Campinas", catalog)
    assert next(item for item in greater["criteria"] if item["concept"] == "property_area")["operator"] == "gt"
    assert next(item for item in less["criteria"] if item["concept"] == "property_area")["operator"] == "lt"


def test_area_language_supports_inclusive_range_and_rejects_reversed_bounds():
    catalog = {"available": True, "concepts": {"municipality": {"available": True, "sources": [{"dataset_id": "car"}]}}}
    result = interpret_question("Imóveis entre 50 e 100 hectares em Campinas", catalog)
    criterion = next(item for item in result["criteria"] if item["concept"] == "property_area")
    assert criterion["operator"] == "within"
    assert criterion["value"] == {"minimum": 50.0, "maximum": 100.0}
    assert criterion["field"] == "perimeter_area_ha"
    assert result["executable"] is True

    reversed_range = interpret_question("Imóveis entre 100 e 50 hectares em Campinas", catalog)
    assert any(item["concept"] == "property_area" for item in reversed_range["unsupported_criteria"])
    assert reversed_range["executable"] is False


def test_area_range_accepts_decimal_comma_and_includes_boundaries():
    catalog = {"available": True, "concepts": {"municipality": {"available": True, "sources": [{"dataset_id": "car"}]}}}
    result = interpret_question("Imóveis entre 12,5 e 30,75 ha em Campinas", catalog)
    criterion = next(item for item in result["criteria"] if item["concept"] == "property_area")
    assert criterion["value"] == {"minimum": 12.5, "maximum": 30.75}
    assert "intervalo inclusivo" in criterion["definition"]

def test_native_vegetation_percentage_is_blocked_with_explanation_and_default_scope():
    result = interpret_question(
        "Imóveis que têm menos de 20% de vegetação natural",
        {"available": True, "concepts": {}},
    )

    blocked = next(
        item for item in result["unsupported_criteria"]
        if item["concept"] == "native_vegetation_percentage"
    )
    assert blocked["requested_value"] == "20"
    assert blocked["operator"] == "lt"
    assert any(
        item["concept"] == "municipality"
        and item["value"] == "Campinas"
        and item["status"] == "default"
        for item in result["criteria"]
    )
    assert result["executable"] is False
    assert result["execution_status"] == "not_implemented"
    assert "não foi executada" in result["message"]
    assert "perímetro CAR" in result["message"]
    assert "Nenhuma contagem" in result["message"]


def test_declared_status_without_location_uses_campinas_default():
    from app.search_intent_api import interpret_question
    catalog = {"available": True, "concepts": {"municipality": {"available": True, "sources": []}, "declared_status": {"available": True, "sources": []}}}
    for status in ("ativos", "pendentes", "suspensos", "cancelados"):
        result = interpret_question(f"Quantos imóveis {status} existem?", catalog)
        municipality = next(item for item in result["criteria"] if item["concept"] == "municipality")
        assert municipality["value"] == "Campinas"
        assert municipality["status"] == "default"
        # O escopo é aplicado, mas o filtro de situação ainda não tem executor.
        assert result["executable"] is False


def test_generic_question_does_not_silently_apply_default_without_coverage():
    from app.search_intent_api import interpret_question
    result = interpret_question("Quais imóveis existem?", {"available": True, "concepts": {"municipality": {"available": True, "sources": []}}})
    assert not any(item["concept"] == "municipality" for item in result["criteria"])
    assert result["executable"] is False
