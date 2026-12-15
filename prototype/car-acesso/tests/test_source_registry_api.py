from fastapi.testclient import TestClient

from app import semantic_api
from app.main import app


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Connection:
    def __init__(self, rows):
        self._rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, *_args, **_kwargs):
        return _Result(self._rows)


def test_semantic_sources_endpoint_combines_configured_adapters_and_registered_layers(monkeypatch):
    metadata = {
        "dataset_id": "sp_campinas_hidrografia",
        "file_name": "SP_Campinas_HIDROGRAFIA.gpkg",
        "source_name": "Prefeitura de Campinas",
        "source_url": "https://example.invalid/hydro",
        "source_license": "Dados públicos",
        "source_version": "2026",
        "captured_at": "2026-12-15",
        "row_count": 50,
        "dataset_type": "gpkg",
        "geometry_column": "geom",
        "geometry_type": "MULTILINESTRING",
        "srs_id": 4674,
        "coverage_metadata": {
            "schema_version": "1.0.0", "scope": "municipality", "completeness": "complete",
            "municipality": {"name": "Campinas", "uf": "SP", "ibge_code": "3509502"},
            "boundary": {"provider": "IBGE", "source_id": "ibge_intramunicipal_boundaries_2022_sp",
                "url": "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/",
                "reference_year": 2022},
            "validation": {"status": "validated", "method": "spatial_overlay_review",
                "validated_at": "2026-12-15", "reviewed_by": "equipe-tecnica"},
        },
        "columns": [
            {"name": "cod_imovel", "type": "VARCHAR"},
            {"name": "municipio", "type": "VARCHAR"},
        ],
    }
    monkeypatch.setattr(semantic_api, "dsn_configured", lambda: True)
    monkeypatch.setattr(semantic_api, "connect", lambda: _Connection([(metadata,)]))

    response = TestClient(app).get("/api/v1/semantic/sources")

    assert response.status_code == 200
    payload = response.json()
    adapters = {item["source_id"]: item for item in payload["remote_adapters"]}
    datasets = {item["source_id"]: item for item in payload["registered_datasets"]}
    assert adapters["ibama_car_arcgis"]["availability"] == "configured"
    assert adapters["sicar_wfs_sp"]["coverage"]["published_ufs"] == ["SP"]
    assert datasets["sp_campinas_hidrografia"]["themes"] == ["hydrography"]
    assert datasets["sp_campinas_hidrografia"]["coverage_candidate"]["municipality"] == "Campinas"
    assert datasets["sp_campinas_hidrografia"]["coverage_metadata_status"] == "validated"
    assert payload["administrative_boundary_sources"][0]["source_id"] == "ibge_intramunicipal_boundaries_2022"
    assert payload["source_count"] == 4
