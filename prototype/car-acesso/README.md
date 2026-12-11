# CAR Acesso — MVP técnico

Primeira fatia funcional do Desafio 3 do InovaCAR. O protótipo importa múltiplos CSVs e GeoPackages para tabelas independentes no DuckDB, registra proveniência e oferece consulta filtrada, exportação CSV, pré-seleção espacial por bounding box e busca de um mesmo código de imóvel entre conjuntos.

> Estado: MVP técnico em validação. Não é serviço oficial, não integra APIs autenticadas do SICAR e não certifica regularidade ambiental. A publicação ou redistribuição dos dados depende de licença, finalidade e autorização verificadas.

## Requisitos e instalação

- Python 3.11 ou superior.
- Arquivos cuja origem e condições de uso tenham sido verificadas.

Na pasta prototype/car-acesso:

    python -m venv .venv
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\.venv\Scripts\Activate.ps1
    pip install -e ".[dev]"

## Importar conjuntos

CSV/TXT (aceita separador ponto e vírgula ou vírgula, decimal brasileiro e BOM UTF-8):

    python -m app.ingest "C:\dados\SP_Campinas_APP.csv" --fonte "Consulta Pública CAR" --url "https://consulta.car.gov.br/" --licenca "Pendente de confirmação" --versao "Campinas / versão baixada"

GeoPackage:

    python -m app.ingest "C:\dados\SP_Campinas_APP.gpkg" --fonte "Consulta Pública CAR" --url "https://consulta.car.gov.br/" --licenca "Pendente de confirmação" --versao "dados-car-campinas-v1"

Cada arquivo/camada é armazenado em tabela própria. Importar um novo tema não substitui os anteriores. Cada conjunto recebe identificador, nome de tabela, tipo, fonte, URL, licença declarada, versão, data de captura, quantidade de registros, esquema, nome e tamanho do arquivo e SHA-256.

Execute o comando uma vez para cada arquivo. O banco persistente fica em data/car_acesso.duckdb; não coloque o banco nem dados pessoais no Git.

## GeoPackage e geometrias

- As tabelas de atributos e feições registradas em gpkg_contents são importadas.
- As colunas originais são mantidas; a geometria é armazenada como BLOB binário.
- Quando o cabeçalho GeoPackage contém envelope XY, a ingestão extrai quatro colunas auxiliares: __bbox_min_x, __bbox_min_y, __bbox_max_x e __bbox_max_y.
- O tipo de geometria e o sistema de referência são registrados nos metadados da camada.
- O filtro espacial atual é uma pré-seleção por caixa delimitadora. Ainda não executa interseção topológica exata entre polígonos.

## Executar e verificar

    uvicorn app.main:app --reload

- Interface: http://127.0.0.1:8000
- Saúde: http://127.0.0.1:8000/api/v1/health
- Catálogo: http://127.0.0.1:8000/api/v1/catalog
- Documentação interativa: http://127.0.0.1:8000/docs

## Consultar

POST /api/v1/query:

    {
      "dataset_id": "sp_campinas_app",
      "filters": {
        "cod_estado": "SP",
        "municipio": "Campinas"
      },
      "fields": ["cod_imovel", "municipio", "num_area"],
      "limit": 100,
      "offset": 0
    }

Para camada com envelope XY, acrescente bbox com a ordem [min_x, min_y, max_x, max_y], usando as coordenadas do sistema de referência da camada:

    "bbox": [-47.2, -23.1, -46.8, -22.7]

A caixa seleciona envelopes que se sobrepõem ao retângulo consultado. Para resultado cartográfico preciso, ainda será necessária a interseção geométrica exata.

## Relacionar temas por imóvel

GET /api/v1/related/{cod_imovel} procura o código em todas as tabelas importadas que contenham a coluna cod_imovel. O retorno agrupa os registros por conjunto, como APP, Reserva Legal e Hidrografia. O código é identificador técnico, não prova de titularidade.

## Exportar

POST /api/v1/export.csv aceita dataset_id, filters, fields e bbox da consulta e gera CSV em streaming, com limite configurável por CAR_ACESSO_MAX_EXPORT_ROWS.

## Testes

    pytest -q

A CI baixa o GeoPackage APP do Release, confere o SHA-256 e executa teste de integração com o arquivo publicado, além de testes sintéticos de CSV brasileiro, múltiplos conjuntos, exportação em lotes, preservação de geometria, filtro espacial por bounding box e relacionamento entre temas.

## Limitações ainda abertas

- A caixa delimitadora é uma pré-seleção espacial; falta interseção exata com geometrias.
- A interface web ainda apresenta o conjunto mais recente do catálogo; a seleção visual entre vários conjuntos precisa ser refinada.
- O relacionamento por cod_imovel é uma busca entre tabelas, não um mecanismo configurável de junções.
- Não há autenticação multiusuário, autorização, filas de exportação, implantação pública ou integração com APIs autenticadas do SICAR.
- Ainda falta importar e validar todos os CSVs e GeoPackages de Campinas em conjunto, medir desempenho e confirmar licença e termos de cada download.
- Não usar dados pessoais nem publicar ou redistribuir arquivos ou resultados antes de validar base legal, licença, finalidade e autorização. Não contornar CAPTCHA ou controles de acesso.

## Fontes

- Consulta Pública do CAR: https://consulta.car.gov.br/
- Página institucional SICAR: https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar
- Dados abertos: https://dados.gov.br/
- Release do GeoPackage Campinas APP: https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/tag/dados-car-campinas-v1


## Importação em lote dos dados de Campinas (Windows)

Depois de atualizar a branch, abra PowerShell na pasta do projeto e execute:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\importar-campinas.ps1

O script baixa o GeoPackage APP do Release quando necessário, confere o SHA-256 e importa todos os CSVs da pasta data/originais/csv e GeoPackages da pasta data/originais/cpkg. Cada conjunto é mantido em tabela própria. A licença é registrada como pendente de confirmação; o script não autoriza redistribuição.
