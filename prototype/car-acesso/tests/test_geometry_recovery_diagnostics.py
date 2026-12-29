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
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters",
                        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("primary unavailable")))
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
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters",
                        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("primary unavailable")))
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
    assert recovered == (expected, "sicar_wfs_sp")


def test_area_calculation_reports_union_stage_without_exposing_geometry(monkeypatch):
    feature = {
        "geometry": {
            "type": "Polygon",
            "coordinates": [[
                [-47.0, -22.0], [-47.0, -22.1],
                [-47.1, -22.1], [-47.1, -22.0],
                [-47.0, -22.0],
            ]],
        },
        "properties": {"cod_imovel": "PRIVATE-CAR-CODE"},
    }

    def fail_union(_geometries):
        raise RuntimeError("synthetic GEOS failure")

    monkeypatch.setattr(search_intent_api, "unary_union", fail_union)
    with pytest.raises(search_intent_api.AreaCalculationStageError) as error:
        search_intent_api._calculate_perimeter_area_ha([feature])

    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        error.value, "geometry_calculation"
    )
    assert diagnostic["reason_code"] == "geometry_union_failed"
    assert diagnostic["stage"] == "geometry_union"
    assert "PRIVATE-CAR-CODE" not in str(diagnostic)


def test_area_calculation_reports_projection_setup_stage(monkeypatch):
    def fail_transformer(*args, **kwargs):
        raise RuntimeError("synthetic projection failure")

    monkeypatch.setattr(search_intent_api.Transformer, "from_crs", fail_transformer)
    with pytest.raises(search_intent_api.AreaCalculationStageError) as error:
        search_intent_api._calculate_perimeter_area_ha([])

    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        error.value, "geometry_calculation"
    )
    assert diagnostic["reason_code"] == "projection_transformer_failed"
    assert diagnostic["stage"] == "projection_setup"


def _exact_result(geometry, code="CAR-TEST", total=1, has_more=False):
    return {
        "number_matched": total,
        "number_returned": 1,
        "limit": 2,
        "has_more": has_more,
        "features": [{"geometry": geometry, "properties": {"cod_imovel": code}}],
    }


def _polygon():
    return {"type": "Polygon", "coordinates": [[
        [-47.0, -22.0], [-47.0, -22.1], [-47.1, -22.1],
        [-47.1, -22.0], [-47.0, -22.0],
    ]]}


def test_recovery_prefers_exact_unsimplified_primary(monkeypatch):
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf", lambda municipality: "SP")
    calls = []
    def primary(*args, **kwargs):
        calls.append(kwargs)
        return _exact_result(_polygon())
    def forbidden(*args, **kwargs):
        pytest.fail("WFS must not be called when primary recovery succeeds")
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", primary)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", forbidden)
    assert search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas"
    ) == (_polygon(), "sicar_arcgis")
    assert calls[0]["property_codes"] == ["CAR-TEST"]
    assert calls[0]["include_count"] is True
    assert "generalization_tolerance" not in calls[0]


def test_recovery_uses_wfs_after_primary_transport_failure(monkeypatch):
    def unavailable(*args, **kwargs):
        raise RuntimeError("synthetic primary transport failure")
    calls = []
    def fallback(*args, **kwargs):
        calls.append(kwargs)
        return _exact_result(_polygon())
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", unavailable)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", fallback)
    assert search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas"
    ) == (_polygon(), "sicar_wfs_sp")
    assert calls[0]["property_codes"] == ["CAR-TEST"]


@pytest.mark.parametrize("result", [
    _exact_result(_polygon(), total=2),
    _exact_result(_polygon(), has_more=True),
    _exact_result(_polygon(), code="OTHER-CODE"),
])
def test_recovery_rejects_unconfirmed_or_wrong_primary_and_fallback(monkeypatch, result):
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters",
                        lambda *args, **kwargs: result)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters",
                        lambda *args, **kwargs: result)
    with pytest.raises(ValueError, match="geometria única"):
        search_intent_api._recover_malformed_perimeter_geometry(
            {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas"
        )



def test_recovery_reuses_resolved_uf_and_does_not_resolve_again(monkeypatch):
    calls = []
    monkeypatch.setattr(search_intent_api, "resolve_municipality_uf",
                        lambda municipality: pytest.fail("UF should be reused"))
    def primary(*args, **kwargs):
        calls.append(kwargs)
        return _exact_result(_polygon())
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", primary)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters",
                        lambda *args, **kwargs: pytest.fail("WFS must not run"))
    assert search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas", uf="SP"
    ) == (_polygon(), "sicar_arcgis")
    assert calls[0]["uf"] == "SP"


def test_recovery_reports_both_failed_sources_without_raw_messages(monkeypatch):
    def primary(*args, **kwargs):
        raise RuntimeError("private URL and upstream detail")
    def fallback(*args, **kwargs):
        raise TimeoutError("private endpoint detail")
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", primary)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", fallback)
    with pytest.raises(RuntimeError, match="fontes primária e secundária") as caught:
        search_intent_api._recover_malformed_perimeter_geometry(
            {"properties": {"cod_imovel": "SECRET-CAR"}}, "Campinas", uf="SP"
        )
    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        caught.value, "geometry_recovery"
    )
    assert caught.value.primary_error_type == "RuntimeError"
    assert caught.value.fallback_error_type == "TimeoutError"
    assert diagnostic["primary_error_type"] == "RuntimeError"
    assert diagnostic["fallback_error_type"] == "TimeoutError"
    assert "SECRET-CAR" not in str(diagnostic)
    assert "private" not in str(diagnostic)

def test_recovery_accepts_one_exact_primary_when_count_endpoint_is_unavailable(monkeypatch):
    result = _exact_result(_polygon(), total=None)
    monkeypatch.setattr(
        search_intent_api, "fetch_arcgis_property_perimeters",
        lambda *args, **kwargs: result,
    )
    monkeypatch.setattr(
        search_intent_api, "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: pytest.fail("WFS must not run when bounded exact primary result is unique"),
    )

    assert search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas", uf="SP"
    ) == (_polygon(), "sicar_arcgis")


def test_recovery_diagnostic_exposes_only_safe_primary_and_fallback_reason_codes():
    error = RuntimeError("As fontes primária e secundária falharam na recuperação exata da geometria.")
    error.primary_error_type = "ValueError"
    error.fallback_error_type = "RuntimeError"
    error.primary_reason_code = "exact_match_not_unique"
    error.fallback_reason_code = "wfs_transport_error"
    diagnostic = search_intent_api._safe_area_recovery_diagnostic(error, "geometry_recovery")

    assert diagnostic["primary_reason_code"] == "exact_match_not_unique"
    assert diagnostic["fallback_reason_code"] == "wfs_transport_error"
    assert "secret" not in str(diagnostic)

def test_recovery_diagnostic_exposes_nested_transport_cause_without_raw_details(monkeypatch):
    from urllib.error import URLError

    def primary(*_args, **_kwargs):
        try:
            raise TypeError("private geometry payload")
        except TypeError as cause:
            error = ValueError("A geometria recuperada não pôde ser interpretada.")
            error.reason_code = "geometry_parse_failed"
            raise error from cause

    def fallback(*_args, **_kwargs):
        try:
            raise ConnectionResetError(104, "private connection detail")
        except ConnectionResetError as cause:
            error = RuntimeError("Serviço público SICAR indisponível ou sem resposta no prazo.")
            error.reason_code = "wfs_transport_error"
            raise error from URLError(cause)

    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters", primary)
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters", fallback)
    with pytest.raises(RuntimeError) as caught:
        search_intent_api._recover_malformed_perimeter_geometry(
            {"properties": {"cod_imovel": "PRIVATE-CAR"}}, "Campinas", uf="SP"
        )

    diagnostic = search_intent_api._safe_area_recovery_diagnostic(
        caught.value, "geometry_recovery"
    )
    assert diagnostic["primary_cause_type"] == "TypeError"
    assert diagnostic["fallback_cause_type"] == "URLError"
    assert diagnostic["fallback_transport_reason_type"] == "ConnectionResetError"
    assert diagnostic["fallback_transport_errno"] == 104
    assert "private" not in str(diagnostic)
    assert "PRIVATE-CAR" not in str(diagnostic)


def test_primary_recovers_four_ordinate_polygon_as_xy(monkeypatch):
    geometry = {"type": "Polygon", "coordinates": [[
        [-47, -22, 0, 9], [-47, -22.1, 0, 9],
        [-47.1, -22.1, 0, 9], [-47.1, -22, 0, 9], [-47, -22, 0, 9],
    ]]}
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters",
                        lambda *a, **k: _exact_result(geometry))
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters",
                        lambda *a, **k: pytest.fail("unexpected fallback"))
    recovered, source = search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas", "SP")
    assert recovered["coordinates"] == [[[ -47, -22], [-47, -22.1], [-47.1, -22.1], [-47.1, -22], [-47, -22]]]
    assert source == "sicar_arcgis"


def test_primary_does_not_accept_invalid_xy_after_dimension_fallback(monkeypatch):
    geometry = _polygon()
    geometry["coordinates"][0][0] = [999, -22, 0, 9]
    monkeypatch.setattr(search_intent_api, "shape", lambda g: (_ for _ in ()).throw(ValueError("invalid")))
    monkeypatch.setattr(search_intent_api, "fetch_arcgis_property_perimeters",
                        lambda *a, **k: _exact_result(geometry))
    monkeypatch.setattr(search_intent_api, "fetch_wfs_property_perimeters",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("unavailable")))
    with pytest.raises(RuntimeError):
        search_intent_api._recover_malformed_perimeter_geometry(
            {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas", "SP")


@pytest.mark.parametrize(("coordinates", "reason"), [
    ([], "empty_coordinates"),
    ([[]], "empty_polygon_component"),
    ([["invalid"]], "ring_not_array"),
    ([[[[1, 2], [3, 4], [5, 6]]]], "ring_too_short"),
    ([[[[1, 2], [3, 4], [5, 6], [7, 8]]]], "ring_not_closed"),
    ([[[[1, 2], [3, 4], [5, 6], [None, 8]]]], "position_xy_not_finite_number"),
    ([[[[1, 2], [3, 4], [5, 6], [1, 2]]]], "geometry_library_rejected_coordinates"),
])
def test_polygon_structure_diagnostic_does_not_expose_coordinates(coordinates, reason):
    geometry = {"type": "MultiPolygon", "coordinates": coordinates}
    assert search_intent_api._polygon_coordinate_structure_reason(geometry) == reason


def test_area_calculation_closes_three_distinct_vertices_without_inventing_area():
    open_ring = [[-47.0, -22.0], [-47.0, -22.1], [-47.1, -22.0]]
    closed_ring = [*open_ring, open_ring[0]]
    def feature(ring):
        return {"geometry": {"type": "Polygon", "coordinates": [ring]},
                "properties": {"cod_imovel": "CAR-TEST"}}
    assert search_intent_api._calculate_perimeter_area_ha([feature(open_ring)]) == pytest.approx(
        search_intent_api._calculate_perimeter_area_ha([feature(closed_ring)])
    )


@pytest.mark.parametrize("ring", [
    [[-47.0, -22.0], [-47.0, -22.1]],
    [[-47.0, -22.0], [-47.0, -22.0], [-47.1, -22.0]],
    [[-47.0, -22.0], [-47.0, float("nan")], [-47.1, -22.0]],
])
def test_short_or_nonfinite_ring_still_fails_closed(ring):
    feature = {"geometry": {"type": "Polygon", "coordinates": [ring]},
               "properties": {"cod_imovel": "CAR-TEST"}}
    expected_error = ValueError if len({tuple(p[:2]) for p in ring if len(p) >= 2}) < 3 else search_intent_api.AreaCalculationError
    with pytest.raises(expected_error):
        search_intent_api._calculate_perimeter_area_ha([feature])


def test_open_multipolygon_ring_is_closed_without_dropping_other_parts():
    ring = [[-47.0, -22.0], [-47.0, -22.1], [-47.1, -22.0]]
    geometry = {"type": "MultiPolygon", "coordinates": [[[ *ring ]]]}
    closed = search_intent_api._close_unclosed_polygon_rings(geometry)
    assert closed["coordinates"][0][0] == [*ring, ring[0]]
    assert geometry["coordinates"][0][0] == ring


def test_recovery_closes_open_exact_primary_polygon_ring(monkeypatch):
    open_geometry = {"type": "Polygon", "coordinates": [[
        [-47.0, -22.0], [-47.0, -22.1], [-47.1, -22.0],
    ]]}
    monkeypatch.setattr(
        search_intent_api, "fetch_arcgis_property_perimeters",
        lambda *args, **kwargs: _exact_result(open_geometry),
    )
    monkeypatch.setattr(
        search_intent_api, "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: pytest.fail("WFS must not run when exact primary geometry is repaired"),
    )
    recovered, source = search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas", uf="SP"
    )
    assert source == "sicar_arcgis"
    assert recovered["coordinates"][0][-1] == recovered["coordinates"][0][0]
    assert len(recovered["coordinates"][0]) == 4


def test_recovery_closes_open_exact_wfs_fallback_polygon_ring(monkeypatch):
    open_geometry = {"type": "Polygon", "coordinates": [[
        [-47.0, -22.0], [-47.0, -22.1], [-47.1, -22.0],
    ]]}
    monkeypatch.setattr(
        search_intent_api, "fetch_arcgis_property_perimeters",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("primary unavailable")),
    )
    monkeypatch.setattr(
        search_intent_api, "fetch_wfs_property_perimeters",
        lambda *args, **kwargs: _exact_result(open_geometry),
    )
    recovered, source = search_intent_api._recover_malformed_perimeter_geometry(
        {"properties": {"cod_imovel": "CAR-TEST"}}, "Campinas", uf="SP"
    )
    assert source == "sicar_wfs_sp"
    assert recovered["coordinates"][0][-1] == recovered["coordinates"][0][0]
    assert len(recovered["coordinates"][0]) == 4


def test_degenerate_exterior_component_is_removed_only_when_valid_multipolygon_part_remains():
    valid = _polygon()["coordinates"]
    geometry = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[ -47.0, -22.0], [-47.0, -22.0]]],
            valid,
        ],
    }
    cleaned = search_intent_api._remove_degenerate_zero_area_rings(geometry)
    assert cleaned["coordinates"] == [valid]
    assert len(cleaned["coordinates"]) == 1


def test_degenerate_polygon_exterior_fails_closed_when_it_is_the_only_part():
    geometry = {
        "type": "Polygon",
        "coordinates": [[[ -47.0, -22.0], [-47.0, -22.0]]],
    }
    with pytest.raises(ValueError, match="Contorno externo sem área"):
        search_intent_api._remove_degenerate_zero_area_rings(geometry)


def test_degenerate_interior_ring_is_removed_without_changing_polygon_area():
    geometry = _polygon()
    geometry["coordinates"].append([[-47.05, -22.05], [-47.05, -22.05]])
    cleaned = search_intent_api._remove_degenerate_zero_area_rings(geometry)
    assert len(cleaned["coordinates"]) == 1
    assert len(cleaned["coordinates"][0]) == len(_polygon()["coordinates"][0])
    assert search_intent_api._calculate_perimeter_area_ha([{
        "geometry": cleaned,
        "properties": {"cod_imovel": "CAR-TEST"},
    }]) == pytest.approx(search_intent_api._calculate_perimeter_area_ha([{
        "geometry": _polygon(),
        "properties": {"cod_imovel": "CAR-TEST"},
    }]))
