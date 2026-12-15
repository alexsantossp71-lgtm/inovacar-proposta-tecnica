from app import search_intent_api as api


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Connection:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, *_args, **_kwargs):
        return _Rows([({
            "dataset_id": "sp_campinas_app",
            "geometry_column": "geom",
            "geometry_type": "MULTIPOLYGON",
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
                },
            "columns": [
                {"name": "cod_imovel", "type": "VARCHAR"},
                {"name": "municipio", "type": "VARCHAR"},
                {"name": "nom_tema", "type": "VARCHAR"},
            ],
        },)])


def _perimeter():
    return {
        "type": "Feature",
        "geometry": {"type": "Polygon", "coordinates": []},
        "properties": {
            "cod_imovel": "CAR-1",
            "municipio": "Campinas",
            "uf": "SP",
            "status_imovel": "AT",
            "feature_kind": "property_perimeter",
            "source_file": "IBAMA test",
        },
    }


def _catalog():
    return {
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
    }


def _setup(monkeypatch, query_features):
    monkeypatch.setattr(api, "_catalog", _catalog)
    monkeypatch.setattr(api, "connect", lambda: _Connection())
    monkeypatch.setattr(api, "resolve_municipality_uf", lambda _name: "SP")
    monkeypatch.setattr(api, "fetch_arcgis_property_perimeters", lambda *_args, **_kwargs: {
        "features": [_perimeter()],
        "number_matched": 1,
        "has_more": False,
        "source": "IBAMA test",
    })
    monkeypatch.setattr(api, "query_features", query_features)


def test_execute_search_paginates_all_local_thematic_records(monkeypatch):
    calls = []

    def paged_query(dataset_id, *, filters, limit, offset, include_geometry, target_srid):
        calls.append({"dataset_id": dataset_id, "limit": limit, "offset": offset})
        total = 501
        start = offset
        stop = min(offset + limit, total)
        return {
            "total": total,
            "records": [{
                "geometry": {"type": "Polygon", "coordinates": []},
                "properties": {
                    "cod_imovel": "CAR-1",
                    "municipio": "Campinas",
                    "nom_tema": "APP",
                },
            } for _ in range(stop - start)],
        }

    _setup(monkeypatch, paged_query)

    response = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    results = response["results"]
    source = results["thematic_sources"][0]

    assert calls == [
        {"dataset_id": "sp_campinas_app", "limit": 500, "offset": 0},
        {"dataset_id": "sp_campinas_app", "limit": 500, "offset": 500},
    ]
    assert results["matched_feature_count"] == 501
    assert results["thematic_rows_fetched"] == 501
    assert results["thematic_complete"] is True
    assert results["thematic_truncated"] is False
    assert source["source_total"] == 501
    assert source["rows_fetched"] == 501
    assert source["geometries_returned"] == 501
    assert source["complete"] is True
    assert source["status"] == "complete"
    assert results["returned_feature_count"] == 502


def test_execute_search_reports_partial_thematic_source_when_later_page_fails(monkeypatch):
    calls = []

    def failing_second_page(dataset_id, *, filters, limit, offset, include_geometry, target_srid):
        calls.append(offset)
        if offset:
            raise TimeoutError("timeout on second page")
        return {
            "total": 800,
            "records": [{
                "geometry": {"type": "Polygon", "coordinates": []},
                "properties": {
                    "cod_imovel": "CAR-1",
                    "municipio": "Campinas",
                    "nom_tema": "APP",
                },
            } for _ in range(limit)],
        }

    _setup(monkeypatch, failing_second_page)

    response = api.execute_search(api.InterpretRequest(question="Encontre imóveis em Campinas"))
    results = response["results"]
    source = results["thematic_sources"][0]

    assert calls == [0, 500]
    assert source["source_total"] == 800
    assert source["rows_fetched"] == 500
    assert source["complete"] is False
    assert source["status"] == "error"
    assert source["error"] == "TimeoutError"
    assert results["thematic_complete"] is False
    assert results["failed_datasets"] == [{
        "dataset_id": "sp_campinas_app",
        "error": "TimeoutError",
        "records_fetched": 500,
        "source_total": 800,
    }]
