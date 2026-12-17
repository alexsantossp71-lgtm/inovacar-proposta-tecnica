"""Conservative source registry and deterministic source-selection policy.

This module only describes and ranks sources. It never calls remote services.
A source marked "configured" has an adapter in the codebase; it is not thereby
declared live, complete, current, or validated for every municipality.
"""
from __future__ import annotations

from typing import Any

from app.sicar_arcgis import LAYER_ID_BY_UF, SERVICE_ROOT
from app.sicar_wfs import WFS_ENDPOINT, WFS_LAYER


THEME_TOKENS: dict[str, tuple[str, ...]] = {
    "hydrography": ("hidrografia", "hidro"),
    "native_vegetation": ("vegetacao_nativa", "vegetacao nativa"),
    "app": ("_app", "app_"),
    "legal_reserve": ("reserva_legal", "reserva legal"),
    "restricted_use": ("uso_restrito", "uso restrito"),
    "administrative_easement": ("servidao_administrativa", "servidão administrativa"),
    "fallow_area": ("area_pousio", "área de pousio"),
    "consolidated_area": ("area_consolidada", "área consolidada"),
}

CRITERION_THEME_MAP = {
    "distance_to_hydrography": "hydrography",
    "native_vegetation_percentage": "native_vegetation",
    "area_protected": "app",
    "legal_reserve": "legal_reserve",
    "restricted_use": "restricted_use",
}


def _field_names(dataset: dict[str, Any]) -> set[str]:
    return {
        str(column.get("name"))
        for column in (dataset.get("columns") or [])
        if isinstance(column, dict) and column.get("name")
    }


def validated_coverage_metadata(value: Any) -> dict[str, Any] | None:
    """Accept geographic scope only with explicit and auditable validation metadata."""
    if not isinstance(value, dict) or value.get("schema_version") != "1.0.0":
        return None
    municipality, boundary, validation = value.get("municipality"), value.get("boundary"), value.get("validation")
    if not all(isinstance(v, dict) for v in (municipality, boundary, validation)):
        return None
    name = str(municipality.get("name") or "").strip()
    uf = str(municipality.get("uf") or "").strip().upper()
    ibge_code = str(municipality.get("ibge_code") or "").strip()
    provider = str(boundary.get("provider") or "").strip()
    boundary_id = str(boundary.get("source_id") or "").strip()
    boundary_url = str(boundary.get("url") or "").strip()
    reference_year = boundary.get("reference_year")
    method = str(validation.get("method") or "").strip()
    validated_at = str(validation.get("validated_at") or "").strip()
    reviewer = str(validation.get("reviewed_by") or "").strip()
    if value.get("scope") != "municipality" or value.get("completeness") != "complete":
        return None
    if not name or len(uf) != 2 or not uf.isalpha() or len(ibge_code) != 7 or not ibge_code.isdigit():
        return None
    if provider not in {"IBGE", "Prefeitura Municipal de Campinas"}:
        return None
    if not boundary_id or not boundary_url.startswith("https://") or not reference_year:
        return None
    if validation.get("status") != "validated" or method not in {
        "spatial_overlay_review", "official_boundary_intersection_and_completeness_review"
    } or not validated_at or not reviewer:
        return None
    return {
        "scope_candidate": "municipality", "municipality": name, "uf": uf,
        "ibge_municipality_code": ibge_code, "completeness": "complete",
        "evidence": "explicit_official_boundary_validation",
        "boundary_source": provider, "boundary_dataset_id": boundary_id,
        "boundary_url": boundary_url, "boundary_reference_year": reference_year,
        "validation_method": method, "validated_at": validated_at, "reviewed_by": reviewer,
    }


def _coverage_metadata_status(dataset: dict[str, Any], coverage: dict[str, Any] | None) -> str:
    if coverage:
        return "validated"
    return "provided_but_unverified" if dataset.get("coverage_metadata") else "missing"


def _infer_themes(dataset: dict[str, Any]) -> list[str]:
    searchable = " ".join((
        str(dataset.get("dataset_id") or ""),
        str(dataset.get("file_name") or ""),
    )).casefold()
    return [
        theme
        for theme, tokens in THEME_TOKENS.items()
        if any(token in searchable for token in tokens)
    ]


def _remote_adapters() -> list[dict[str, Any]]:
    return [
        {
            "source_id": "ibama_car_arcgis",
            "name": "IBAMA · CAR_NACIONAL · Área do Imóvel",
            "provider": "IBAMA",
            "source_kind": "remote_adapter",
            "service_type": "arcgis_feature_service",
            "service_url": SERVICE_ROOT,
            "role": "property_perimeter",
            "availability": "configured",
            "validation_level": "adapter_configured; availability must be checked at query time",
            "coverage": {
                "scope": "federation_unit",
                "published_ufs": sorted(LAYER_ID_BY_UF),
                "all_ufs_individually_validated": False,
                "layer_ids": {uf: layer_id for uf, layer_id in LAYER_ID_BY_UF.items()},
            },
            "capabilities": ["property_perimeter", "municipality", "declared_status"],
            "requires": ["municipality", "uf_resolution"],
            "priority": 100,
            "selection_rule": "Fonte primária de perímetros; resolver município/UF pelo IBGE antes da consulta.",
            "limitations": [
                "A lista de camadas publicadas não significa que cada UF foi validada em produção.",
                "Área declarada da camada não é habilitada como hectares sem confirmação documental.",
                "O CAR é declaratório e não comprova propriedade, posse ou regularidade ambiental.",
            ],
        },
        {
            "source_id": "sicar_wfs_sp",
            "name": "SICAR público · GeoServer · perímetros declarados de SP",
            "provider": "SICAR",
            "source_kind": "remote_adapter",
            "service_type": "ogc_wfs",
            "service_url": WFS_ENDPOINT,
            "layer": WFS_LAYER,
            "role": "property_perimeter_fallback",
            "availability": "configured",
            "validation_level": "fallback adapter configured; selected only after UF resolution",
            "coverage": {
                "scope": "federation_unit",
                "published_ufs": ["SP"],
                "all_municipalities_individually_validated": False,
            },
            "capabilities": ["property_perimeter", "municipality", "declared_status"],
            "requires": ["municipality", "uf=SP"],
            "priority": 50,
            "fallback_for": "ibama_car_arcgis",
            "selection_rule": "Fallback somente se o IBGE resolver a localidade como SP e a fonte primária falhar ou não retornar geometrias.",
            "limitations": [
                "Cobertura estadual de SP; não usar para outras UFs.",
                "Atributo de área não será usado como hectares até validação documental.",
            ],
        },
    ]


def _public_environmental_catalog_sources() -> list[dict[str, Any]]:
    """Public thematic references; catalog presence never implies local ingestion."""
    return [
        {
            "source_id": "sicar_public_environmental_themes",
            "name": "SICAR · Dados abertos do CAR · temas ambientais declarados",
            "provider": "Serviço Florestal Brasileiro / SICAR",
            "source_kind": "official_public_catalog_reference",
            "catalog_url": "https://consulta.car.gov.br/",
            "geoservices_catalog_url": "https://consulta.car.gov.br/geoservices",
            "availability": "public_catalog_available_not_ingested",
            "access_mode": "public_download_portal_and_geoservices_catalog",
            "update_frequency": "monthly_public_portal_statement",
            "reference_scope": "Brazil",
            "themes": [
                "app", "legal_reserve", "native_vegetation", "consolidated_area",
                "restricted_use", "fallow_area", "administrative_easement",
            ],
            "capabilities": ["declared_environmental_themes", "public_download"],
            "limitations": [
                "O Consulta Pública disponibiliza catálogo de geosserviços e downloads públicos; a existência do serviço não comprova que o endpoint esteja estável, sem restrições ou pronto para ingestão automatizada.",
                "A referência do catálogo não comprova que cada tema esteja baixado ou carregado no PostGIS.",
                "Os temas do CAR representam informações declaradas no cadastro e não certificam situação ambiental, domínio ou posse.",
                "Cada arquivo deve ser verificado quanto a versão, data, cobertura municipal, licença, CRS, esquema e integridade antes da ingestão.",
            ],
        },
        {
            "source_id": "mapbiomas_land_cover_collection_11",
            "name": "MapBiomas · Cobertura e Uso da Terra · Coleção 11",
            "provider": "Projeto MapBiomas",
            "source_kind": "public_remote_raster_catalog_reference",
            "catalog_url": "https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/",
            "asset_id": "projects/mapbiomas-public/assets/brazil/lulc/collection11/mapbiomas_brazil_collection11_coverage_v3",
            "annual_geotiff_url_template": "https://storage.googleapis.com/mapbiomas-public/initiatives/brasil/collection11/lulc/coverage/brazil_coverage/brazil_coverage-col11_{year}.tif",
            "availability": "public_catalog_available_not_ingested",
            "access_mode": "public_annual_geotiff_or_google_earth_engine_asset",
            "public_geotiff_available_without_gee_account": True,
            "reference_year": 2025,
            "time_series": {"start_year": 1985, "end_year": 2025},
            "nominal_resolution_m": 30,
            "capabilities": ["land_cover_classification", "land_use_history", "raster_overlay_candidate"],
            "limitations": [
                "O GeoTIFF anual público é disponibilizado em escala nacional; o recorte de Campinas, validação do arquivo e armazenamento local ainda precisam ser implementados.",
                "O acesso ao asset via Earth Engine depende de conta/projeto compatível; o GeoTIFF público é uma alternativa que não exige essa conta, mas pode exigir transferência e processamento de arquivo grande.",
                "A classificação é temática por pixel e não equivale a delimitação cadastral de APP, Reserva Legal ou imóvel rural.",
                "A Coleção 11 deve ser citada com sua versão e ano; revisões de coleção podem alterar a série histórica.",
            ],
        },
        {
            "source_id": "mapbiomas_municipal_statistics_collection_11",
            "name": "MapBiomas · Estatísticas municipais · Coleção 11",
            "provider": "Projeto MapBiomas",
            "source_kind": "public_statistics_catalog_reference",
            "catalog_url": "https://brasil.mapbiomas.org/downloads/estatisticas/",
            "product_url": "https://brasil.mapbiomas.org/iniciativas-e-produtos/cobertura-e-uso-da-terra/cobertura-30m/cobertura/",
            "availability": "public_catalog_listed_download_action_unresolved",
            "access_mode": "official_statistics_catalog_ui_download_pending_direct_asset_resolution",
            "catalog_listing": "Biomas, Estados e Municípios · Cobertura 30m · Coleção 11",
            "source_license": "CC BY 4.0 · atribuição obrigatória",
            "reference_year": 2025,
            "time_series": {"start_year": 1985, "end_year": 2025},
            "spatial_level": "municipality",
            "unit": "ha",
            "capabilities": ["municipal_land_cover_statistics", "environmental_bi_dashboard"],
            "limitations": [
                "A tabela estatística municipal ainda não foi baixada nem integrada ao aplicativo.",
                "Os dados são estatísticas agregadas por município, classe e ano; não identificam imóveis rurais individuais nem substituem o raster para análises espaciais.",
                "Validar código IBGE do município, versão, esquema, unidade e eventual desagregação por bioma antes de agregar ou comparar séries.",
                "A Coleção 11 é classificação temática por sensoriamento remoto, não certificação de conformidade ambiental.",
            ],
        },
    ]


def build_source_registry(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Build registry entries from persisted metadata plus configured adapters."""
    local_sources: list[dict[str, Any]] = []
    for dataset in datasets:
        fields = _field_names(dataset)
        has_geometry = bool(dataset.get("geometry_column"))
        themes = _infer_themes(dataset)
        coverage = validated_coverage_metadata(dataset.get("coverage_metadata"))
        capabilities: list[str] = []
        if "cod_imovel" in fields:
            capabilities.append("property_identifier")
        if "municipio" in fields:
            capabilities.append("municipality")
        if {"cod_imovel", "municipio"}.issubset(fields):
            capabilities.append("property_join_key")
        if "ind_status" in fields or "status_imovel" in fields:
            capabilities.append("declared_status")
        if has_geometry:
            capabilities.append("geometry")
        local_sources.append({
            "source_id": str(dataset.get("dataset_id") or ""),
            "name": dataset.get("source_name") or dataset.get("file_name") or dataset.get("dataset_id"),
            "provider": dataset.get("source_name"),
            "source_kind": "registered_dataset",
            "dataset_type": dataset.get("dataset_type"),
            "table_name": dataset.get("table_name"),
            "source_url": dataset.get("source_url"),
            "source_license": dataset.get("source_license"),
            "source_version": dataset.get("source_version"),
            "captured_at": dataset.get("captured_at"),
            "row_count": dataset.get("row_count"),
            "file_name": dataset.get("file_name"),
            "sha256": dataset.get("sha256"),
            "geometry_column": dataset.get("geometry_column"),
            "geometry_type": dataset.get("geometry_type"),
            "srid": dataset.get("srs_id"),
            "has_geometry": has_geometry,
            "fields": sorted(fields),
            "capabilities": capabilities,
            "themes": themes,
            "coverage_candidate": coverage,
            "coverage_metadata": dataset.get("coverage_metadata"),
            "coverage_metadata_status": _coverage_metadata_status(dataset, coverage),
            "availability": "registered",
            "validation_level": "metadata_registered; runtime and geographic completeness not implied",
            "notes": dataset.get("notes"),
        })

    adapters = _remote_adapters()
    environmental_reference_sources = _public_environmental_catalog_sources()
    # O catálogo deve refletir o PostGIS real: o status "publicado, não importado"
    # fica desatualizado assim que a malha é registrada no banco.
    district_candidates = []
    for dataset in datasets:
        fields = _field_names(dataset)
        if (
            dataset.get("source_name") == "IBGE · Malha de Distritos · Censo Demográfico 2022"
            and dataset.get("source_version") == "Censo Demográfico 2022 · malha distrital por UF · SP"
            and dataset.get("geometry_column")
            and {"cd_mun", "cd_dist", "nm_dist"}.issubset({field.casefold() for field in fields})
        ):
            district_candidates.append(dataset)

    district_availability = (
        "registered_in_postgis" if len(district_candidates) == 1
        else "ambiguous_multiple_registered_layers" if len(district_candidates) > 1
        else "published_not_ingested"
    )
    district_dataset = district_candidates[0] if len(district_candidates) == 1 else None
    administrative_boundary_sources = [{
        "source_id": "ibge_intramunicipal_boundaries_2022",
        "name": "IBGE · Malha de Distritos, Subdistritos e Bairros · Censo 2022",
        "provider": "IBGE",
        "source_kind": "official_dataset_catalog_entry",
        "service_type": "geopackage_download",
        "source_url": (
            district_dataset.get("source_url") if district_dataset
            else "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_de_setores_censitarios__divisoes_intramunicipais/censo_2022/distritos/gpkg/UF/SP/"
        ),
        "availability": district_availability,
        "registered_dataset_id": district_dataset.get("dataset_id") if district_dataset else None,
        "registered_row_count": district_dataset.get("row_count") if district_dataset else None,
        "registered_srid": district_dataset.get("srs_id") if district_dataset else None,
        "captured_at": district_dataset.get("captured_at") if district_dataset else None,
        "reference_year": 2022,
        "coverage": {"scope": "state", "uf": "SP", "municipality_code": "3509502"},
        "capabilities": ["district_boundary", "subdistrict_boundary", "census_neighborhood_reference"],
        "limitations": [
            "A presença no PostGIS comprova registro da camada, não validação dos limites pela legislação municipal vigente.",
            "A malha do Censo 2022 deve ser confrontada com a divisão administrativa e a legislação municipal antes de ser usada como limite atual.",
            "Bairros estatísticos, distritos, subdistritos, subprefeituras e regiões administrativas não são conceitos intercambiáveis.",
            "A camada é referência estatística; não habilita automaticamente filtros territoriais de imóveis.",
        ],
    }]
    return {
        "version": "1.1.0",
        "selection_mode": "deterministic_metadata_and_capability_match",
        "source_count": len(adapters) + len(local_sources) + len(administrative_boundary_sources) + len(environmental_reference_sources),
        "remote_adapter_count": len(adapters),
        "registered_dataset_count": len(local_sources),
        "administrative_boundary_source_count": len(administrative_boundary_sources),
        "environmental_reference_source_count": len(environmental_reference_sources),
        "remote_adapters": adapters,
        "registered_datasets": local_sources,
        "administrative_boundary_sources": administrative_boundary_sources,
        "environmental_reference_sources": environmental_reference_sources,
        "notices": [
            "Fontes configuradas ou registradas não comprovam disponibilidade, atualidade ou cobertura integral.",
            "Município só pode ser inferido de metadados explícitos, completos e validados; nome de arquivo e ID não provam cobertura.",
            "Uma fonte só pode ser selecionada para execução quando localidade, atributos, geometria e método forem compatíveis.",
            (
                "A malha distrital do IBGE está registrada no PostGIS como referência estatística; "
                "isso não valida seus limites perante a legislação municipal."
                if district_availability == "registered_in_postgis"
                else "A malha intramunicipal do IBGE está publicada, mas ainda não foi registrada no PostGIS."
                if district_availability == "published_not_ingested"
                else "Há múltiplas camadas distritais IBGE registradas; a fonte precisa ser desambiguada antes do uso."
            ),
        ],
    }


def _matches_municipality(source: dict[str, Any], municipality: str) -> bool:
    coverage = source.get("coverage_candidate") or {}
    covered = str(coverage.get("municipality") or "").casefold()
    return bool(covered and covered == municipality.casefold())


def select_sources_for_plan(
    plan: dict[str, Any],
    registry: dict[str, Any],
) -> dict[str, Any]:
    """Rank source candidates and explain why each is or is not executable."""
    location = plan.get("location") or {}
    municipality = location.get("name") if location.get("kind") == "municipality" else location.get("parent_name")
    location_resolved = location.get("kind") == "municipality" and location.get("resolution") in {"explicit", "inferred"}
    location_unresolved = location.get("resolution") == "unresolved" or not municipality
    adapters = registry.get("remote_adapters") or []
    datasets = registry.get("registered_datasets") or []

    primary_sources: list[dict[str, Any]] = []
    fallback_sources: list[dict[str, Any]] = []
    enrichment_sources: list[dict[str, Any]] = []
    supporting_candidates: list[dict[str, Any]] = []
    blocked_criteria: list[dict[str, Any]] = []
    decisions: list[str] = []

    if location_unresolved:
        decisions.append("Nenhuma fonte de perímetro foi liberada porque a localidade não foi resolvida em nível municipal.")
    else:
        primary = next((item for item in adapters if item.get("source_id") == "ibama_car_arcgis"), None)
        fallback = next((item for item in adapters if item.get("source_id") == "sicar_wfs_sp"), None)
        if primary:
            primary_sources.append({
                "source_id": primary["source_id"],
                "name": primary["name"],
                "role": "primary",
                "priority": primary["priority"],
                "selection_reason": "Consulta de perímetros CAR por município; a UF será resolvida pela API oficial do IBGE antes da chamada.",
                "prerequisites": primary["requires"],
            })
        if fallback:
            fallback_sources.append({
                "source_id": fallback["source_id"],
                "name": fallback["name"],
                "role": "conditional_fallback",
                "priority": fallback["priority"],
                "selection_reason": "Só pode ser acionada se a UF resolvida for SP e a fonte primária não produzir perímetros utilizáveis.",
                "condition": "resolved_uf == 'SP' and primary_source_failed_or_empty",
            })
        decisions.append("IBAMA ArcGIS foi priorizado como fonte de perímetros; SICAR WFS/SP foi mantido como fallback condicional.")

        for dataset in datasets:
            if not dataset.get("has_geometry"):
                continue
            if not {"cod_imovel", "municipio"}.issubset(set(dataset.get("fields") or [])):
                continue
            if not _matches_municipality(dataset, str(municipality)):
                continue
            enrichment_sources.append({
                "source_id": dataset["source_id"],
                "name": dataset.get("name") or dataset["source_id"],
                "role": "thematic_enrichment_candidate",
                "selection_reason": "Camada local com geometria, código CAR e cobertura municipal explicitamente validada contra limite oficial.",
                "theme_tags": dataset.get("themes") or [],
                "coverage_evidence": (dataset.get("coverage_candidate") or {}).get("evidence"),
                "coverage_boundary_source": (dataset.get("coverage_candidate") or {}).get("boundary_source"),
                "coverage_boundary_reference_year": (dataset.get("coverage_candidate") or {}).get("boundary_reference_year"),
            })

    # Filtro de presença declarada: consulta município no atributo da própria
    # camada do CAR e relaciona feições pelo código CAR. Não presume cobertura
    # cartográfica completa nem validade jurídica da declaração.
    app_filter_requested = any(
        item.get("concept") == "declared_app_presence"
        and item.get("status") != "blocked"
        for item in (plan.get("criteria") or [])
    )
    if app_filter_requested and not location_unresolved:
        for dataset in datasets:
            fields = set(dataset.get("fields") or [])
            if (
                "app" not in (dataset.get("themes") or [])
                or not dataset.get("has_geometry")
                or not {"cod_imovel", "municipio"}.issubset(fields)
            ):
                continue
            if any(item.get("source_id") == dataset.get("source_id") for item in enrichment_sources):
                continue
            enrichment_sources.append({
                "source_id": dataset["source_id"],
                "name": dataset.get("name") or dataset["source_id"],
                "role": "declared_theme_filter",
                "method": "municipality_attribute_and_car_code_join",
                "selection_reason": (
                    "Filtro de presença de APP declarada: consulta pelo atributo municipio e vínculo pelo código CAR. "
                    "A cobertura cartográfica municipal integral e a validade legal da declaração não são presumidas."
                ),
                "theme_tags": ["app"],
                "coverage_evidence": "municipality_attribute_filter_only",
                "coverage_boundary_source": None,
                "coverage_boundary_reference_year": None,
            })

    for criterion in plan.get("criteria") or []:
        if criterion.get("status") != "blocked":
            continue
        concept = criterion.get("concept")
        theme = CRITERION_THEME_MAP.get(str(concept))
        candidates = [
            dataset for dataset in datasets
            if theme and theme in (dataset.get("themes") or [])
            and dataset.get("has_geometry")
            and (not municipality or _matches_municipality(dataset, str(municipality)))
        ]
        for dataset in candidates:
            supporting_candidates.append({
                "source_id": dataset["source_id"],
                "name": dataset.get("name") or dataset["source_id"],
                "for_criterion": concept,
                "role": "supporting_layer_candidate",
                "selection_status": "method_pending",
                "selection_reason": "A camada temática existe no catálogo, mas o método de cruzamento ou cálculo necessário ainda não foi validado.",
            })
        blocked_criteria.append({
            "concept": concept,
            "requested_value": criterion.get("value"),
            "unit": criterion.get("unit"),
            "reason": criterion.get("explanation") or "Critério bloqueado pelo plano de pesquisa.",
            "candidate_sources": [item["source_id"] for item in candidates],
        })

    all_sources = primary_sources + fallback_sources + enrichment_sources + supporting_candidates
    if location_unresolved:
        status = "blocked"
    elif blocked_criteria:
        status = "partial"
    elif primary_sources:
        status = "ready_for_source_execution"
    else:
        status = "no_compatible_source"

    return {
        "status": status,
        "execution_started": False,
        "location": {
            "municipality": municipality,
            "resolution": location.get("resolution"),
            "scope_note": (plan.get("coverage") or {}).get("note"),
        },
        "primary_sources": primary_sources,
        "fallback_sources": fallback_sources,
        "enrichment_sources": enrichment_sources,
        "supporting_candidates": supporting_candidates,
        "blocked_criteria": blocked_criteria,
        "decision_log": decisions,
        "selected_source_count": len(all_sources),
        "notices": [
            "Esta etapa seleciona candidatos; não consulta serviços externos.",
            "Fontes candidatas não são tratadas como dados já consultados.",
            "O fallback WFS só poderá ser usado após resolver a UF como SP.",
        ],
    }
