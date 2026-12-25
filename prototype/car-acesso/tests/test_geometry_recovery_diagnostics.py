import pytest

from app import search_intent_api


def test_recovery_diagnostic_distinguishes_missing_car_code():
    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        ValueError("Não há código CAR para recuperação exata da geometria."),
        "geometry_recovery",
    )
    assert diagnostic["reason_code"] == "fallback_car_code_missing"
    assert diagnostic["stage"] == "geometry_recovery"


def test_recovery_diagnostic_distinguishes_unreadable_fallback_geometry():
    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        ValueError("A geometria alternativa não pôde ser interpretada."),
        "geometry_recovery",
    )
    assert diagnostic["reason_code"] == "fallback_geometry_parse_failed"


def test_recovery_diagnostic_distinguishes_non_polygon_fallback():
    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        ValueError("A geometria alternativa não equivale a uma geometria poligonal."),
        "geometry_recovery",
    )
    assert diagnostic["reason_code"] == "fallback_geometry_not_polygon"


def test_recovery_rejects_non_polygon_even_when_wfs_matches_exactly(monkeypatch):
    monkeypatch.setattr(
        search_intent_api,
        "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: {
            "number_matched": 1,
            "features": [{
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-47.0, -22.0], [-47.1, -22.1]],
                },
                "properties": {"cod_imovel": "CAR-TEST"},
            }],
        },
    )
    with pytest.raises(ValueError, match="geometria poligonal"):
        search_intent_api._recover_malformed_perimeter_geometry(
            {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas"
        )


def test_recovery_rejects_unreadable_fallback_geometry(monkeypatch):
    monkeypatch.setattr(
        search_intent_api,
        "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: {
            "number_matched": 1,
            "features": [{
                "geometry": {"type": "Polygon", "coordinates": [["invalid"]]},
                "properties": {"cod_imovel": "CAR-TEST"},
            }],
        },
    )
    with pytest.raises(ValueError, match="não pôde ser interpretada"):
        search_intent_api._recover_malformed_perimeter_geometry(
            {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas"
        )


def test_recovery_accepts_one_valid_exact_polygon(monkeypatch):
    expected = {
        "type": "Polygon",
        "coordinates": [[
            [-47.0, -22.0], [-47.0, -22.1],
            [-47.1, -22.1], [-47.1, -22.0],
            [-47.0, -22.0],
        ]],
    }
    monkeypatch.setattr(
        search_intent_api,
        "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: {
            "number_matched": 1,
            "features": [{
                "geometry": expected,
                "properties": {"cod_imovel": "CAR-TEST"},
            }],
        },
    )
    recovered = search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas"
    )
    assert recovered == expected


def _valid_perimeter_feature(code="CAR-TEST"):
    return {
        "type": "Feature",
        "properties": {"cod_imovel": code},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-47.0, -22.0], [-47.0, -22.1],
                [-47.1, -22.1], [-47.1, -22.0],
                [-47.0, -22.0],
            ]],
        },
    }


def test_area_calculation_reports_union_stage_without_leaking_property_code(monkeypatch):
    def fail_union(_geometries):
        raise RuntimeError("internal geometry failure")

    monkeypatch.setattr(search_intent_api, "unary_union", fail_union)
    with pytest.raises(search_intent_api.AreaCalculationError) as caught:
        search_intent_api._calculate_perimeter_area_ha([_valid_perimeter_feature()])
    assert caught.value.reason_code == "geometry_union_failed"
    assert caught.value.stage == "geometry_union"
    assert type(caught.value.__cause__).__name__ == "RuntimeError"
    assert "CAR-TEST" not in str(caught.value)


def test_area_calculation_reports_projection_stage(monkeypatch):
    def fail_projection(*_args, **_kwargs):
        raise RuntimeError("projection failure")

    monkeypatch.setattr(search_intent_api, "transform_geometry", fail_projection)
    with pytest.raises(search_intent_api.AreaCalculationError) as caught:
        search_intent_api._calculate_perimeter_area_ha([_valid_perimeter_feature()])
    assert caught.value.reason_code == "geometry_projection_failed"
    assert caught.value.stage == "geometry_projection"


def test_area_calculation_rejects_non_polygonal_geometry():
    feature = _valid_perimeter_feature()
    feature["geometry"] = {
        "type": "LineString",
        "coordinates": [[-47.0, -22.0], [-47.1, -22.1]],
    }
    with pytest.raises(search_intent_api.AreaCalculationError) as caught:
        search_intent_api._calculate_perimeter_area_ha([feature])
    assert caught.value.reason_code == "geometry_not_polygonal"


def test_area_calculation_diagnostic_includes_safe_stage_and_cause_type():
    try:
        raise RuntimeError("private provider response")
    except RuntimeError as cause:
        error = search_intent_api.AreaCalculationError(
            "geometry_union_failed", 4, "geometry_union"
        )
        error.__cause__ = cause
    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        error, "geometry_calculation"
    )
    assert diagnostic["reason_code"] == "geometry_union_failed"
    assert diagnostic["stage"] == "geometry_union"
    assert diagnostic["cause_type"] == "RuntimeError"
    assert diagnostic["feature_index"] == 4
    assert "private provider response" not in str(diagnostic)
