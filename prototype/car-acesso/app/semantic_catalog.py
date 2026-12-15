"""Catálogo semântico conservador derivado dos metadados reais dos conjuntos CAR."""
from __future__ import annotations

from typing import Any

# Somente campos com significado suficientemente evidente recebem um conceito
# inicial. Campos numéricos e datas ambíguas permanecem indisponíveis para filtros
# semânticos até que a documentação da fonte confirme sua definição e unidade.
CONCEPTS: dict[str, dict[str, Any]] = {
    "theme_area_hectares": {
        "label": "Área do tema",
        "synonyms": ["área do tema", "área temática", "hectares do tema"],
        "field": "num_area",
        "definition": "Área do tema em hectares, conforme o dicionário das camadas temáticas consultadas.",
        "queryable": True,
        "value_type": "number",
        "unit": "ha",
        "caution": "Representa a área da feição temática, não a área total do imóvel rural.",
    },
    "property_identifier": {
        "label": "Código do imóvel",
        "synonyms": ["código do imóvel", "código CAR", "identificador do imóvel"],
        "field": "cod_imovel",
        "definition": "Identificador declaratório do imóvel informado no conjunto de origem.",
        "queryable": True,
        "value_type": "text",
        "caution": "A correspondência do código não comprova propriedade, posse ou validação cadastral.",
    },
    "municipality": {
        "label": "Município",
        "synonyms": ["município", "cidade", "município do imóvel"],
        "field": "municipio",
        "definition": "Nome do município informado no registro de origem.",
        "queryable": True,
        "value_type": "text",
        "caution": "A cobertura territorial depende dos conjuntos efetivamente carregados.",
    },
    "state_code": {
        "label": "UF",
        "synonyms": ["estado", "UF", "unidade da federação"],
        "field": "cod_estado",
        "definition": "Código da unidade da federação informado no registro.",
        "queryable": True,
        "value_type": "text",
        "caution": "Campo de origem; não substitui validação de código IBGE.",
    },
    "theme": {
        "label": "Tema ambiental/cadastral",
        "synonyms": ["tema", "camada temática", "tipo de tema"],
        "field": "nom_tema",
        "definition": "Descrição do tema associada ao registro na fonte.",
        "queryable": True,
        "value_type": "text",
        "caution": "O tema não deve ser interpretado como conclusão de regularidade.",
    },
    "condition": {
        "label": "Descrição da condição",
        "synonyms": ["condição", "descrição da condição", "análise declarada"],
        "field": "des_condic",
        "definition": "Descrição de condição registrada na fonte.",
        "queryable": True,
        "value_type": "text",
        "caution": "Texto declaratório da origem; não equivale a parecer ou certificação do InovaCAR.",
    },
    "declared_status": {
        "label": "Situação informada",
        "synonyms": ["situação", "status", "situação declarada"],
        "field": "ind_status",
        "definition": "Situação do cadastro no CAR conforme o dicionário dos temas: AT (Ativo), PE (Pendente), SU (Suspenso), CA (Cancelado).",
        "queryable": True,
        "value_type": "text",
        "caution": "É a situação informada no cadastro; não constitui certificação de regularidade ambiental.",
    },
}

VERIFIED_THEME_DATASET_IDS = {
    "sp_campinas_vegetacao_nativa_vegetacao_nativa",
    "sp_campinas_vegetacao_nativa",
    "sp_campinas_uso_restrito_uso_restrito",
    "sp_campinas_uso_restrito",
    "sp_campinas_servidao_administrativa_servidao_administrativa",
    "sp_campinas_servidao_administrativa",
    "sp_campinas_reserva_legal_reserva_legal",
    "sp_campinas_reserva_legal",
    "sp_campinas_hidrografia_hidrografia",
    "sp_campinas_hidrografia",
    "sp_campinas_area_pousio_area_pousio",
    "sp_campinas_area_pousio",
    "sp_campinas_area_consolidada_area_consolidada",
    "sp_campinas_area_consolidada",
    "sp_campinas_app_app",
    "sp_campinas_app",
}

UNCONFIRMED_FIELDS: dict[str, dict[str, Any]] = {
    "dat_criaca": {
        "label": "Data de criação (dat_criaca)",
        "reason": "O significado temporal e a semântica de origem precisam ser confirmados antes de filtros.",
        "queryable": False,
    },
    "dat_atuali": {
        "label": "Data de atualização (dat_atuali)",
        "reason": "A referência temporal e o evento de atualização precisam ser confirmados na documentação da fonte.",
        "queryable": False,
    },
    "mod_fiscal": {
        "label": "Módulo fiscal (mod_fiscal)",
        "reason": "Unidade, regra de cálculo e referência territorial ainda precisam ser confirmadas.",
        "queryable": False,
    },
}


def build_semantic_catalog(datasets: list[dict[str, Any]]) -> dict[str, Any]:
    """Associa conceitos conservadores aos conjuntos que realmente possuem os campos."""
    normalized: list[dict[str, Any]] = []
    for dataset in datasets:
        columns = dataset.get("columns") or []
        names = {
            item.get("name")
            for item in columns
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }
        normalized.append({
            "dataset_id": dataset.get("dataset_id"),
            "file_name": dataset.get("file_name"),
            "dataset_type": dataset.get("dataset_type"),
            "row_count": int(dataset.get("row_count") or 0),
            "has_geometry": bool(dataset.get("geometry_column")),
            "geometry_type": dataset.get("geometry_type"),
            "srid": dataset.get("srs_id"),
            "source_version": dataset.get("source_version"),
            "captured_at": dataset.get("captured_at"),
            "source_license": dataset.get("source_license"),
            "coverage_metadata": dataset.get("coverage_metadata"),
            "fields": names,
        })

    concepts = []
    for concept_id, definition in CONCEPTS.items():
        if concept_id == "theme_area_hectares":
            candidates = [
                {
                    "dataset_id": item["dataset_id"],
                    "file_name": item["file_name"],
                    "dataset_type": item["dataset_type"],
                    "row_count": item["row_count"],
                    "has_geometry": item["has_geometry"],
                    "geometry_type": item["geometry_type"],
                    "srid": item["srid"],
                    "source_version": item["source_version"],
                    "captured_at": item["captured_at"],
                    "source_license": item["source_license"],
                    "coverage_metadata": item["coverage_metadata"],
                }
                for item in normalized
                if "num_area" in item["fields"]
                and item["dataset_id"] in VERIFIED_THEME_DATASET_IDS
            ]
        else:
            candidates = [
            {
                "dataset_id": item["dataset_id"],
                "file_name": item["file_name"],
                "dataset_type": item["dataset_type"],
                "row_count": item["row_count"],
                "has_geometry": item["has_geometry"],
                    "geometry_type": item["geometry_type"],
                    "srid": item["srid"],
                "source_version": item["source_version"],
                "captured_at": item["captured_at"],
                "source_license": item["source_license"],
                "coverage_metadata": item["coverage_metadata"],
            }
                for item in normalized
                if definition["field"] in item["fields"]
            ]
        concepts.append({
            "concept_id": concept_id,
            **definition,
            "available": bool(candidates),
            "sources": candidates,
        })

    unconfirmed = []
    for field, definition in UNCONFIRMED_FIELDS.items():
        candidates = [
            {"dataset_id": item["dataset_id"], "file_name": item["file_name"]}
            for item in normalized if field in item["fields"]
        ]
        if candidates:
            unconfirmed.append({
                "field": field,
                **definition,
                "sources": candidates,
            })

    return {
        "version": "0.1.0",
        "mode": "conservative",
        "concepts": concepts,
        "unconfirmed_fields": unconfirmed,
        "dataset_count": len(normalized),
        "notice": (
            "O catálogo descreve apenas campos encontrados nos metadados carregados. "
            "Disponibilidade de campo não comprova completude, atualidade, licença ou validação oficial."
        ),
    }
