# CAR Acesso — aplicativo de consulta seletiva ao CAR

**Classificação atual:** protótipo funcional local e ambiente de validação. **Não é o produto final nem deve ser exposto diretamente à internet.** A direção aprovada é evoluir para uma plataforma web pública, acessada pelo navegador e hospedada em ambiente administrado e autorizado. A arquitetura-alvo está documentada em [Arquitetura-alvo — CAR Acesso como plataforma on-line](../../docs/05-proposta-tecnica/arquitetura-alvo-car-acesso-plataforma-online.md).

Aplicativo local de desenvolvimento do Desafio 3 do InovaCAR. Importa conjuntos CSV/TXT e GeoPackage para DuckDB, registra proveniência, permite consultas por atributos, busca um código de imóvel em vários temas, realiza interseção espacial exata com uma caixa retangular e apresenta feições em mapa por GeoJSON.

> **Escopo:** protótipo funcional para arquivos públicos que o operador tenha autorização para utilizar. Não é um serviço oficial do SICAR, não acessa APIs institucionais autenticadas e não certifica regularidade ambiental, propriedade ou posse.

## Recursos

- Catálogo de conjuntos com fonte, arquivo, versão, data de captura, licença declarada, SHA-256, número de registros e metadados geométricos.
- Importação independente de vários CSV/TXT e GeoPackages; reimportar um tema não remove os outros.
- CSV com BOM UTF-8, delimitador ponto e vírgula ou vírgula e decimal brasileiro.
- GeoPackage: importa tabelas de atributos e feições; preserva geometria original como BLOB; registra coluna, tipo geométrico e SRID.
- Consulta por qualquer coluna existente, seleção de campos e paginação.
- Busca de cod_imovel entre todos os temas importados.
- Recorte espacial: pré-seleção por envelope GeoPackage e confirmação por interseção da geometria real (Shapely).
- API GeoJSON transforma coordenadas do SRID da camada para EPSG:4326 para exibição em mapa.
- Exportação CSV em streaming; quando há recorte espacial, aplica a mesma interseção geométrica exata.
- Limites de segurança para tamanho de página, quantidade de filtros, valores por filtro, candidatos espaciais e linhas exportadas.

## Requisitos

- Python 3.11 ou superior.
- Windows PowerShell, Linux ou macOS.
- Acesso à internet no primeiro setup para instalar dependências e, no script Windows, baixar o GeoPackage APP do Release.
- Navegador com acesso à internet para carregar Leaflet e mapas-base OpenStreetMap.

## Instalação no Windows

No PowerShell, a partir da pasta prototype/car-acesso:

    python -m venv .venv
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e ".[dev]"

Para instalar também o adaptador PostgreSQL/PostGIS (etapa de migração):

    pip install -e ".[dev,postgres]"

## Importar o pacote Campinas de uma vez

Com o ambiente virtual ativado, na pasta prototype/car-acesso:

    .\importar-campinas.ps1

O script:
1. Localiza os CSVs em data/originais/csv.
2. Localiza os GeoPackages em data/originais/cpkg.
3. Baixa SP_Campinas_APP.gpkg do Release se o arquivo ainda não estiver na pasta.
4. Confere o SHA-256 esperado do GeoPackage APP.
5. Importa cada arquivo sem sobrescrever os demais conjuntos.
6. Interrompe ao primeiro erro e informa qual arquivo falhou.

O banco persistente fica em data/car_acesso.duckdb. Os arquivos originais e o banco não devem ser publicados novamente sem avaliação de licença e autorização.

Para importar somente um arquivo:

    python -m app.ingest "C:\dados\SP_Campinas_APP.csv" --fonte "Consulta Pública CAR" --url "https://consulta.car.gov.br/" --licenca "Pendente de confirmação" --versao "Campinas / versão baixada"

GeoPackage:

    python -m app.ingest "C:\dados\SP_Campinas_APP.gpkg" --fonte "Consulta Pública CAR" --url "https://consulta.car.gov.br/" --licenca "Pendente de confirmação" --versao "dados-car-campinas-v1"

## Iniciar

    uvicorn app.main:app --reload

- Aplicativo: http://127.0.0.1:8000
- Saúde da API: http://127.0.0.1:8000/api/v1/health
- Catálogo: http://127.0.0.1:8000/api/v1/catalog
- Documentação interativa: http://127.0.0.1:8000/docs

Para encerrar, use Ctrl+C no terminal do servidor.

## Endpoints

| Método | Endpoint | Função |
|---|---|---|
| GET | /api/v1/health | Estado do serviço |
| GET | /api/v1/catalog | Catálogo e metadados |
| POST | /api/v1/query | Consulta por atributos, paginação e bbox |
| POST | /api/v1/geojson | Feições GeoJSON para mapa |
| GET | /api/v1/related/{cod_imovel} | Relaciona temas pelo código do imóvel |
| POST | /api/v1/export.csv | Exportação CSV com filtros e recorte |
| GET | /api/v1/export.csv | Compatibilidade com filtros simples legados |

### Exemplo de consulta

POST /api/v1/query:

    {
      "dataset_id": "sp_campinas_app_app",
      "filters": {
        "cod_estado": "SP",
        "municipio": "Campinas"
      },
      "fields": ["cod_imovel", "municipio", "num_area"],
      "limit": 100,
      "offset": 0
    }

### Exemplo de recorte espacial

Inclua bbox com [min_x, min_y, max_x, max_y], usando o SRID original da camada:

    {
      "dataset_id": "sp_campinas_app_app",
      "fields": ["cod_imovel", "municipio", "num_area"],
      "bbox": [-47.2, -23.1, -46.8, -22.7],
      "limit": 100,
      "offset": 0
    }

A consulta primeiro utiliza os envelopes do GeoPackage para reduzir candidatos e depois verifica a interseção real da geometria com o retângulo. Há um limite configurável de candidatos para evitar consultas espaciais excessivamente amplas.

### Relacionar temas

GET /api/v1/related/{cod_imovel} pesquisa o código em todas as tabelas que tenham a coluna cod_imovel.

### GeoJSON

POST /api/v1/geojson aceita os mesmos filtros, campos, paginação e bbox. O retorno é uma FeatureCollection; as coordenadas são transformadas para EPSG:4326 para compatibilidade com mapas web.

### Exportação

POST /api/v1/export.csv aceita dataset_id, filters, fields, bbox, limit e offset. A exportação espacial usa a mesma verificação de interseção exata e é transmitida em lotes. Colunas binárias de geometria não são exportadas diretamente como CSV.

## Configurações por variável de ambiente

| Variável | Padrão | Finalidade |
|---|---:|---|
| CAR_ACESSO_DB_PATH | ./data/car_acesso.duckdb | Caminho do banco DuckDB |
| CAR_ACESSO_MAX_PAGE_SIZE | 500 | Máximo de registros por página |
| CAR_ACESSO_MAX_EXPORT_ROWS | 50000 | Limite de candidatos/linhas exportadas |
| CAR_ACESSO_MAX_SPATIAL_CANDIDATES | 100000 | Limite de candidatos antes da interseção geométrica |

## Testes automatizados

Na pasta prototype/car-acesso:

    pytest -q

O GitHub Actions:
- instala o aplicativo e suas dependências;
- baixa o GeoPackage APP publicado no Release;
- verifica o SHA-256;
- executa testes unitários de CSV, consulta, exportação em lotes, filtros e relacionamentos;
- importa o GeoPackage APP real;
- importa os CSVs e GeoPackages de Campinas versionados no repositório e verifica os conjuntos;
- inicia um serviço PostGIS no CI e testa criação do esquema, inserção de geometria, filtro por atributo e interseção espacial.

## Segurança, privacidade e uso dos dados

- Não insira CPF, CNPJ, nomes de titulares ou outros dados pessoais no protótipo.
- Não publique o banco DuckDB, arquivos originais ou exportações sem confirmar licença, base legal, finalidade e autorização.
- Não contorne CAPTCHA, autenticação ou controles do portal oficial.
- APIs institucionais autenticadas do SICAR dependem de credenciais e autorização próprias; não são acessadas por este MVP.
- O CAR é declaratório. Resultados deste aplicativo não equivalem a análise oficial, validação ambiental ou prova de domínio/posse.

## Preparar PostgreSQL/PostGIS para desenvolvimento

O adaptador PostGIS e o migrador DuckDB → PostGIS foram adicionados como etapa inicial de evolução. Eles ainda não substituem o banco DuckDB usado pela API atual.

1. Copie .env.example para .env.
2. Inicie o PostGIS local:

    docker compose -f compose.postgis.yaml up -d

3. Instale a dependência opcional:

    pip install -e ".[dev,postgres]"

4. Configure a conexão no mesmo terminal:

    $env:CAR_ACESSO_POSTGRES_DSN = "postgresql://car_acesso@127.0.0.1:5433/car_acesso"

5. Com o DuckDB preenchido pelo importador Campinas, execute primeiro a migração de um conjunto pequeno e depois os demais:

    python -m app.migrate_postgis --dataset sp_campinas_app_app
    python -m app.migrate_postgis

O migrador preserva os atributos em JSONB, converte o cabeçalho GeoPackage Binary para WKB, cria geometrias PostGIS com o SRID de origem e migra em lotes. Cada conjunto é substituído em uma transação. O destino usa índice GiST para geometria, índice por conjunto e índices auxiliares para atributos e cod_imovel.

**Atenção:** o Compose de desenvolvimento usa autenticação trust sem senha e publica a porta exclusivamente em 127.0.0.1. É uma configuração restrita ao computador local; não reutilize em rede compartilhada ou produção. Em ambiente real, configure autenticação SCRAM, segredos gerenciados, firewall e TLS. O adaptador PostGIS possui rotas HTTP isoladas para consulta, busca relacionada e exportação CSV, mas as rotas originais do MVP continuam usando DuckDB. A troca completa do backend principal, autorização por campo, autenticação, testes de carga e homologação são etapas posteriores. Não exponha a porta 5433 à internet. Não use dados cuja licença/autorização não permita importação ou publicação.

### Rotas HTTP experimentais do PostGIS

Depois de migrar ao menos um conjunto, o backend oferece endpoints separados, sem alterar o comportamento DuckDB já existente:

| Método | Endpoint | Função |
|---|---|---|
| GET | /api/v1/postgis/health | Verifica conexão e extensão PostGIS |
| GET | /api/v1/postgis/catalog | Lista conjuntos migrados |
| POST | /api/v1/postgis/query | Consulta atributos, paginação e recorte espacial |
| GET | /api/v1/postgis/related/{cod_imovel} | Pesquisa um código de imóvel entre os conjuntos migrados |
| POST | /api/v1/postgis/export.csv | Exporta resultado filtrado em CSV por lotes |

Exemplo de POST /api/v1/postgis/query:

    {
      "dataset_id": "sp_campinas_app_app",
      "filters": {"municipio": "Campinas"},
      "fields": ["cod_imovel", "municipio"],
      "bbox": [-47.2, -23.1, -46.8, -22.7],
      "limit": 100,
      "offset": 0
    }

A bbox destas rotas é interpretada em EPSG:4326 (longitude/latitude); o PostGIS a transforma para o SRID de origem de cada feição. As geometrias retornadas em GeoJSON são transformadas para EPSG:4326.

A busca relacionada consulta somente conjuntos cujo catálogo declara o campo cod_imovel e retorna até 100 correspondências por conjunto, indicando quando o resultado foi truncado. A exportação CSV aceita os mesmos filtros, campos e bbox da consulta, transmite os dados em páginas de até 500 registros e respeita CAR_ACESSO_MAX_EXPORT_ROWS (padrão: 50.000). O cabeçalho CSV é retornado mesmo quando não há registros. Campos binários não são exportados.

Configure CAR_ACESSO_POSTGRES_DSN no ambiente da API. Sem essa variável ou sem o esquema inicializado, as rotas retornam HTTP 503; isso não afeta as rotas DuckDB.

Para encerrar o banco de desenvolvimento:

    docker compose -f compose.postgis.yaml down

Os dados persistem no volume Docker; para apagar deliberadamente o banco local, use down -v.

## Papel deste protótipo na arquitetura on-line

Este aplicativo valida a ingestão, a proveniência, os filtros, as consultas espaciais, o GeoJSON e as exportações. Ele continuará sendo usado em desenvolvimento e testes. A versão pública exigirá adaptação para API remota multiusuário, PostgreSQL/PostGIS, autenticação/autorização, limites de uso, observabilidade, exportação assíncrona, segurança e implantação em infraestrutura autorizada. Não publique este servidor local nem altere o bind para acesso externo.

## Limitações e requisitos para produção

- O aplicativo é local e ainda não possui autenticação, autorização multiusuário, auditoria de acesso ou segregação por organização.
- Não há integração institucional autenticada com o SICAR/Conecta gov.br.
- A consulta espacial tem limite de candidatos e não é um motor GIS distribuído; para bases estaduais/nacionais será necessário particionamento, índices espaciais e avaliação de desempenho.
- A interface usa Leaflet e mapas-base OpenStreetMap externos; sem internet, a API continua acessível, mas o mapa-base pode não carregar.
- Ainda é necessária revisão jurídica da licença e dos termos de cada camada e arquivo antes de redistribuição ou disponibilização pública.
- Antes de produção: modelagem de perfis, autenticação, autorização, trilha de auditoria, gestão de segredos, backup/restauração, observabilidade, testes de carga, política de retenção e implantação monitorada.

## Fontes

- Consulta Pública do CAR: https://consulta.car.gov.br/
- Página institucional SICAR: https://www.gov.br/governodigital/pt-br/infraestrutura-nacional-de-dados/territoriais/bases-e-sistemas/sicar
- Dados abertos: https://dados.gov.br/
- Release GeoPackage Campinas APP: https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/tag/dados-car-campinas-v1

## Executar com Docker

Na pasta prototype/car-acesso, depois de importar os dados para a pasta data:

    docker compose up --build -d

Abra http://127.0.0.1:8000. A porta é publicada somente em loopback (127.0.0.1), e a pasta data é montada para persistir o banco. Para parar:

    docker compose down

Não altere a publicação da porta para 0.0.0.0 em ambientes expostos à rede sem implementar autenticação e autorização.


## Implantação na Vercel

A configuração inicial da aplicação web e API serverless está em [`VERCEL_DEPLOYMENT.md`](VERCEL_DEPLOYMENT.md). Configure `CAR_ACESSO_BACKEND=postgis` e `CAR_ACESSO_POSTGRES_DSN` na Vercel; a interface passa a utilizar as rotas PostGIS. A migração dos CSVs e GeoPackages versionados é executada manualmente pelo workflow **Migrar dados Campinas para PostGIS**, após cadastrar o secret `CAR_ACESSO_POSTGRES_DSN` no GitHub Actions e habilitar PostGIS no banco. Não use DuckDB local como armazenamento persistente na Vercel.
