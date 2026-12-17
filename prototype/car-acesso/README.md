# CAR Acesso — aplicativo de consulta seletiva ao CAR

**Classificação atual:** protótipo web de demonstração, implantado na Vercel e conectado ao PostgreSQL/PostGIS. **Não é o produto final nem está homologado como serviço público institucional.** O endereço on-line permite validar a interface e os fluxos técnicos, mas a abertura para uso amplo depende de autenticação, autorização, cotas, auditoria, proteção contra abuso, revisão das licenças e validação operacional. A direção aprovada é evoluir para uma plataforma web pública, hospedada em ambiente administrado e autorizado. Consulte a [Arquitetura-alvo — CAR Acesso como plataforma on-line](../../docs/05-proposta-tecnica/arquitetura-alvo-car-acesso-plataforma-online.md).

Aplicativo de desenvolvimento do Desafio 3 do InovaCAR. Importa conjuntos CSV/TXT e GeoPackage para DuckDB local de preparação, registra proveniência, transfere de forma retomável para PostgreSQL/PostGIS, permite consultas por atributos, busca um código de imóvel em vários temas, realiza interseção espacial e apresenta feições em mapa por GeoJSON.

> **Escopo:** protótipo funcional para arquivos públicos que o operador tenha autorização para utilizar. Não é um serviço oficial do SICAR, não acessa APIs institucionais autenticadas e não certifica regularidade ambiental, propriedade ou posse.

## Recursos

- Catálogo de conjuntos com fonte, arquivo, versão, data de captura, licença declarada, SHA-256, número de registros e metadados geométricos.
- Importação independente de vários CSV/TXT e GeoPackages; reimportar um tema não remove os outros.
- CSV com BOM UTF-8, delimitador ponto e vírgula ou vírgula e decimal brasileiro.
- GeoPackage: importa tabelas de atributos e feições; preserva geometria original como BLOB/WKB; registra coluna, tipo geométrico e SRID.
- Consulta por qualquer coluna existente, seleção de campos e paginação.
- Busca de `cod_imovel` entre todos os temas importados.
- Recorte espacial: no DuckDB via envelope GeoPackage + Shapely; no PostGIS via índice GiST + `ST_Intersects`.
- API GeoJSON transforma coordenadas do SRID da camada para EPSG:4326 para exibição em mapa.
- Exportação CSV em streaming; quando há recorte espacial, aplica a mesma interseção geométrica exata.
- Limites de segurança para tamanho de página, quantidade de filtros, valores por filtro, candidatos espaciais e linhas exportadas.

## Requisitos

- Python 3.11 ou superior.
- Windows PowerShell, Linux ou macOS.
- Sem necessidade de Node.js, Docker ou PostgreSQL local para usar os scripts de migração no Windows.
- Acesso à internet para instalar dependências, baixar `SP_Campinas_APP.gpkg` do Release e conectar ao banco remoto.

## Migração local no Windows para Supabase PostgreSQL/PostGIS

Para preparar e migrar os conjuntos de Campinas de um computador Windows diretamente para o PostgreSQL/PostGIS remoto (consulte [`docs/manual-migracao-windows.md`](docs/manual-migracao-windows.md)):

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\scripts\instalar-migrador.ps1
    .\scripts\migrar-campinas.ps1
    .\scripts\verificar-migracao.ps1

Em caso de interrupção (`Ctrl+C` ou queda de rede), retome sem duplicações consultando o estado real do banco remoto:

    .\scripts\retomar-migracao.ps1

Principais garantias do migrador:
- Download com retomada HTTP `Range`, retries automáticos e verificação SHA-256 (preservando `3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9` para `SP_Campinas_APP.gpkg` e os hashes dos demais 16 arquivos).
- Preparação DuckDB idempotente (pula arquivos inalterados em execuções seguintes).
- Transferência em lotes via `COPY` binário para tabela de staging remota (`car_features_staging`) com checkpoint por lote (`car_migration_checkpoints`) e estado local (`data/migration_state.json`).
- Publicação atômica por conjunto em `car_datasets` e `car_features`, mantendo os dados anteriores disponíveis até a confirmação completa dos lotes.
- Conferência independente entre DuckDB, manifesto e PostGIS (contagens, colunas, nulidade, SRID, `ST_IsValid`, índice GiST e consultas reais).

## Instalação manual para uso local com DuckDB

No PowerShell, a partir da pasta `prototype/car-acesso`:

    python -m venv .venv
    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e ".[dev,postgres]"

Para importar o pacote Campinas apenas para DuckDB local:

    .\importar-campinas.ps1

Ou um arquivo individual:

    python -m app.ingest "C:\dados\SP_Campinas_APP.csv" --fonte "Consulta Pública CAR" --url "https://consulta.car.gov.br/" --licenca "Pendente de confirmação" --versao "Campinas / versão baixada"

## Iniciar localmente

    uvicorn app.main:app --reload

- Aplicativo: http://127.0.0.1:8000
- Saúde da API: http://127.0.0.1:8000/api/v1/health
- Catálogo: http://127.0.0.1:8000/api/v1/catalog
- Documentação interativa: http://127.0.0.1:8000/docs

## Endpoints

Quando `CAR_ACESSO_BACKEND=postgis` (padrão na Vercel), tanto a interface web (via `/api/v1/postgis/*`) quanto as rotas `/api/v1/*` consultam o PostgreSQL/PostGIS. Sem essa configuração, o aplicativo usa o banco DuckDB local.

| Método | Endpoint | Função |
|---|---|---|
| GET | `/api/v1/health` e `/api/v1/postgis/health` | Estado do serviço e backend ativo |
| GET | `/api/v1/catalog` e `/api/v1/postgis/catalog` | Catálogo e metadados |
| POST | `/api/v1/query` e `/api/v1/postgis/query` | Consulta por atributos, paginação e bbox |
| POST | `/api/v1/geojson` e `/api/v1/postgis/geojson` | Feições GeoJSON para mapa |
| GET | `/api/v1/related/{cod_imovel}` e `/api/v1/postgis/related/{cod_imovel}` | Relaciona temas pelo código do imóvel |
| POST | `/api/v1/export.csv` e `/api/v1/postgis/export.csv` | Exportação CSV com filtros e recorte |
| GET | `/api/v1/export.csv` | Compatibilidade com filtros simples |

## Configurações por variável de ambiente

| Variável | Padrão | Finalidade |
|---|---:|---|
| `CAR_ACESSO_BACKEND` | `duckdb` (ou `postgis` na Vercel) | Seleciona o backend principal da API |
| `CAR_ACESSO_POSTGRES_DSN` | — | DSN prioritária do PostgreSQL/PostGIS |
| `POSTGRES_URL_NON_POOLING` | — | Segunda prioridade de DSN (Supabase/Vercel) |
| `POSTGRES_URL` | — | Terceira prioridade de DSN |
| `CAR_ACESSO_DB_PATH` | `./data/car_acesso.duckdb` | Caminho do banco DuckDB local |
| `CAR_ACESSO_MAX_PAGE_SIZE` | `500` | Máximo de registros por página |
| `CAR_ACESSO_MAX_EXPORT_ROWS` | `50000` | Limite de candidatos/linhas exportadas |
| `CAR_ACESSO_MAX_SPATIAL_CANDIDATES` | `100000` | Limite de candidatos espaciais no DuckDB |

## Testes automatizados

Na pasta `prototype/car-acesso`:

    pytest -q

Com serviço PostGIS ativo e GeoPackage real:

    $env:CAR_ACESSO_POSTGRES_DSN = "postgresql://car_acesso@127.0.0.1:5433/car_acesso"
    $env:CAR_ACESSO_REAL_GPKG = ".\data\originais\cpkg\SP_Campinas_APP.gpkg"
    pytest -v

## Segurança, privacidade e uso dos dados

- Não insira CPF, CNPJ, nomes de titulares ou outros dados pessoais no protótipo.
- Nunca versione `.env` nem registre senhas/DSNs em logs ou código-fonte.
- Utilize conexão TLS (`sslmode=require`) para bancos remotos.
- Não contorne CAPTCHA, autenticação ou controles do portal oficial.
- O CAR é declaratório. Resultados deste aplicativo não equivalem a análise oficial, validação ambiental ou prova de domínio/posse.

## Implantação na Vercel

A configuração da aplicação web e API serverless está em [`VERCEL_DEPLOYMENT.md`](VERCEL_DEPLOYMENT.md). Configure `CAR_ACESSO_BACKEND=postgis` e a conexão Supabase (`POSTGRES_URL_NON_POOLING` ou `CAR_ACESSO_POSTGRES_DSN`) na Vercel. A carga dos dados para o banco remoto é executada a partir da estação Windows via [`scripts/migrar-campinas.ps1`](scripts/migrar-campinas.ps1).
