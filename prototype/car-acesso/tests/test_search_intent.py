from app.search_intent_api import interpret_question


def test_property_area_is_not_confused_with_theme_area():
    result = interpret_question(
        "Encontre imóveis com mais de 80 hectares em Campinas",
        {"available": True, "concepts": {}},
    )

    assert result["executable"] is False
    assert result["criteria"] == []
    assert result["unsupported_criteria"][0]["concept"] == "property_area"
    assert "área total do imóvel" in result["unsupported_criteria"][0]["reason"]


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
