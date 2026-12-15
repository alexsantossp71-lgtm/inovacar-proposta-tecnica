from app.semantic_catalog import build_semantic_catalog


def test_semantic_catalog_maps_only_fields_present_in_real_metadata():
    datasets = [
        {
            "dataset_id": "sp_campinas_app_app",
            "file_name": "APP.gpkg",
            "dataset_type": "gpkg",
            "row_count": 100,
            "geometry_column": "the_geom",
            "coverage_metadata": {"schema_version": "1.0.0", "scope": "municipality"},
            "geometry_type": "MULTIPOLYGON",
            "srs_id": 4326,
            "columns": [
                {"name": "cod_imovel", "type": "VARCHAR"},
                {"name": "municipio", "type": "VARCHAR"},
                {"name": "num_area", "type": "DOUBLE"},
                {"name": "the_geom", "type": "BLOB"},
            ],
        },
        {
            "dataset_id": "sp_campinas_area_imovel",
            "file_name": "AREA.csv",
            "dataset_type": "csv",
            "row_count": 50,
            "columns": [
                {"name": "cod_imovel", "type": "VARCHAR"},
                {"name": "dat_atuali", "type": "DATE"},
                {"name": "mod_fiscal", "type": "DOUBLE"},
            ],
        },
    ]

    result = build_semantic_catalog(datasets)
    concepts = {item["concept_id"]: item for item in result["concepts"]}

    assert result["dataset_count"] == 2
    assert concepts["property_identifier"]["available"] is True
    assert len(concepts["property_identifier"]["sources"]) == 2
    assert concepts["municipality"]["available"] is True
    assert concepts["theme"]["available"] is False
    assert concepts["municipality"]["queryable"] is True
    assert concepts["theme_area_hectares"]["unit"] == "ha"
    assert concepts["theme_area_hectares"]["queryable"] is True
    area_source = concepts["theme_area_hectares"]["sources"][0]
    assert area_source["dataset_id"] == "sp_campinas_app_app"
    assert area_source["geometry_type"] == "MULTIPOLYGON"
    assert area_source["srid"] == 4326
    assert area_source["has_geometry"] is True
    assert area_source["row_count"] == 100
    assert area_source["coverage_metadata"]["scope"] == "municipality"

    unconfirmed = {item["field"]: item for item in result["unconfirmed_fields"]}
    assert "num_area" not in unconfirmed
    assert unconfirmed["dat_atuali"]["queryable"] is False
    assert unconfirmed["mod_fiscal"]["queryable"] is False


def test_semantic_catalog_does_not_invent_sources_or_area_units():
    result = build_semantic_catalog([
        {
            "dataset_id": "unknown_dataset",
            "columns": [{"name": "num_area", "type": "DOUBLE"}],
        }
    ])

    concepts = {item["concept_id"]: item for item in result["concepts"]}
    assert concepts["property_identifier"]["available"] is False
    assert concepts["municipality"]["sources"] == []
    area_concept = next(item for item in result["concepts"] if item["concept_id"] == "theme_area_hectares")
    assert area_concept["available"] is False
    assert area_concept["sources"] == []
