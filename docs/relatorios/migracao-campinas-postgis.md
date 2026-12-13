# Relatório Técnico — Migração Local de Dados CAR para PostgreSQL/PostGIS (InovaCAR)

**Data:** 12–13/12/2026  
**Projeto:** InovaCAR — CAR Acesso (Desafio 3)  
**Repositório:** `alexsantossp71-lgtm/inovacar-proposta-tecnica`  
**Versão dos dados:** `dados-car-campinas-v1`  
**Aplicação on-line:** `https://inovacar-proposta-tecnica.vercel.app`  
**Projeto Supabase:** `qupecgprlwhffbbpuonn`

---

## 1. Diagnóstico Inicial (Fase 1)

1. **Execução GitHub Actions `49023236893`:**
   - Encontrada em estado `in_progress` há mais de 24 minutos na etapa `Migrar conjuntos para PostgreSQL/PostGIS`, sem ter concluído sequer o primeiro conjunto (`car_datasets` vazio).
   - O bloqueio transacional em `car_datasets` / `car_features` fazia o startup `lifespan()` da aplicação na Vercel (`CREATE INDEX IF NOT EXISTS ...`) falhar com `psycopg.errors.QueryCanceled: canceling statement due to statement timeout`, derrubando inclusive `GET /`.
   - A execução `49023236893` foi cancelada de forma controlada (`conclusion: cancelled`), restaurando imediatamente `GET /api/v1/health` (HTTP 200, PostGIS `3.3 USE_GEOS=1 USE_PROJ=1 USE_STATS=1`).
2. **Causas da lentidão e fragilidade anteriores:**
   - `app/postgis.py` executava um `INSERT` síncrono por registro em laço Python sobre TLS remoto, dentro de uma única transação por conjunto, sem staging, sem retomada e atualizando índices GIN/GiST a cada linha.
   - `app/ingest.py` (`ingest_gpkg`) usava `duckdb.executemany` linha a linha para BLOBs geométricos, levando **1.475,53 s (~24 min 35 s)** para importar os 17 arquivos de Campinas no DuckDB local.
   - `app/main.py` mantinha `/api/v1/query`, `/api/v1/geojson`, `/api/v1/related/{cod_imovel}` e `/api/v1/export.csv` restritos ao DuckDB mesmo quando `CAR_ACESSO_BACKEND=postgis`, além de executar DDL no `lifespan()` a cada cold start.
   - O host direto `db.qupecgprlwhffbbpuonn.supabase.co` resolve apenas registro DNS `AAAA` (IPv6), falhando em redes Windows exclusivamente IPv4 — devendo-se utilizar a URI **Session Pooler** (porta `5432`) em ambientes IPv4.

---

## 2. Melhorias Implementadas

- **Download verificável e controle de estado (`app/migration_progress.py`):**
  - Manifesto completo dos 17 arquivos de Campinas (9 CSVs + 8 GeoPackages, totalizando 25 conjuntos e 40.010 registros).
  - Download com retomada HTTP `Range` (`206 Partial Content`), retries com backoff, validação de tamanho e SHA-256 (preservando `3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9` para `SP_Campinas_APP.gpkg`).
  - Persistência atômica em `data/migration_state.json` com estados `Pendente`, `Preparando`, `Em transferência`, `Interrompida`, `Concluída` e `Falha`.
- **Otimização da ingestão local DuckDB (`app/ingest.py`):**
  - Substituição de `executemany` em `ingest_gpkg` por carga em lote via CSV temporário + `from_hex()` + `read_csv` com `nullstr` único e tipos explícitos.
  - Tempo de preparação completa dos 17 arquivos caiu de **1.475,53 s** para **24,24 s** (**60,8x mais rápido**), e execuções subsequentes sem alteração levam **1,71 s** (pulo idempotente).
- **Transferência em lotes, staging e retomada segura (`app/postgis.py`, `app/migrate_postgis.py`):**
  - Carga em lotes para `car_features_staging` via `COPY` binário (`FORMAT BINARY`) ou `executemany` em pipeline, com controle de memória por tamanho máximo de lote (`8 MiB`), retry automático em queda de conexão e interrupção controlada via `Ctrl+C` (`SIGINT`).
  - Retomada consulta o estado real no PostgreSQL remoto (`car_datasets`, `car_features_staging`, `car_migration_checkpoints`), reconcilia lacunas e evita duplicações mesmo se `--batch-size` mudar.
  - Publicação atômica por conjunto (`publish_staged_dataset`), mantendo a versão anterior disponível até 100% dos registros estarem confirmados em staging.
  - Resolução segura de DSN (`CAR_ACESSO_POSTGRES_DSN` → `POSTGRES_URL_NON_POOLING` → `POSTGRES_URL` → `DATABASE_URL`), sanitização de parâmetros não-libpq (`supa`, `pgbouncer`), TLS obrigatório para hosts remotos e mascaramento de senhas (`redact_dsn`).
- **Scripts Windows (`prototype/car-acesso/scripts/`):**
  - `instalar-migrador.ps1`, `migrar-campinas.ps1`, `retomar-migracao.ps1`, `verificar-migracao.ps1` e `_comum.ps1`, compatíveis com PowerShell 5.1 e 7+, sem exigir Node.js, Docker ou PostgreSQL local.
- **Integração Vercel/PostGIS (`app/main.py`, `app/postgis_api.py`, `app/static/index.html`):**
  - `lifespan()` usa `ensure_schema_if_missing()` sem DDL bloqueante em cold start.
  - Rotas `/api/v1/*` delegam para PostGIS quando `CAR_ACESSO_BACKEND=postgis`.
  - `query_features` evita serializar GeoJSON quando `include_geometry=False` e utiliza SRID constante para permitir uso do índice GiST `car_features_geom_gist`.
  - `query_related` consolida a busca de `cod_imovel` em uma única consulta SQL.
  - Interface `index.html` detecta o backend via `/api/v1/health` e utiliza `/api/v1/postgis/*` em modo PostGIS.

---

## 3. Hashes SHA-256 e Conjuntos Processados

| Arquivo | Tipo | Tamanho (bytes) | SHA-256 |
|---|---|---:|---|
| `SP_Campinas_APP.gpkg` | GeoPackage (Release) | 32.395.264 | `3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9` |
| `SP_Campinas_AREA_CONSOLIDADA.gpkg` | GeoPackage | 8.204.288 | `7425cefd76ae3425fb2c98b0950425668a27872c8ce88419e92da03996c17fac` |
| `SP_Campinas_AREA_POUSIO.gpkg` | GeoPackage | 57.344 | `56f8e6008a9b6779656857da729704dcc4c0c4a7f0a988030203ec95aa80863d` |
| `SP_Campinas_HIDROGRAFIA.gpkg` | GeoPackage | 13.377.536 | `26cac6611e0a7d6f9c9405baa3c7b486ff3fb18fbae43694e0e97036c49fadb3` |
| `SP_Campinas_RESERVA_LEGAL.gpkg` | GeoPackage | 6.361.088 | `ea0fa21a8ace7665e692c5329b9b76a718cbbbfcdeba6032f67e650b697b82c9` |
| `SP_Campinas_SERVIDAO_ADMINISTRATIVA.gpkg` | GeoPackage | 786.432 | `ee04d5eea4480daacb7daae0b04e215f9b459191250077e3c2bb7dc2ce8c5171` |
| `SP_Campinas_USO_RESTRITO.gpkg` | GeoPackage | 147.456 | `f69e4f126ae75b473a1031867330a0652adef7f6891e304711f724c80f4c0e3f` |
| `SP_Campinas_VEGETACAO_NATIVA.gpkg` | GeoPackage | 6.578.176 | `a0138d14fe192a4abb73738fbbe0c634c6075eeaeeeecb0be1c415953f0e44ac` |
| `SP_Campinas_APP.csv` | CSV | 1.537.760 | `b2a029fbfa52a5b28f51a71e1d3a2317f3b6138aed15f8301c0e774c1377d3da` |
| `SP_Campinas_AREA_CONSOLIDADA.csv` | CSV | 308.761 | `d91f1394974de719aede2111c309554fb5165ef8de6e67bf4fe8242b274e077b` |
| `SP_Campinas_AREA_IMOVEL.csv` | CSV | 425.329 | `4edfa8bdcd0d61eb7c382bb0d80f16f6fb3893ee98261966cd2c59233df0e3da` |
| `SP_Campinas_AREA_POUSIO.csv` | CSV | 1.169 | `67a925ce74eef69575d6953958558aa818572fb2217fcf02652100d65a3d43df` |
| `SP_Campinas_HIDROGRAFIA.csv` | CSV | 423.511 | `f52e11c4172f7f1aa228eac34d72c004c9c646522e0fc537348aa6b4baa9c53e` |
| `SP_Campinas_RESERVA_LEGAL.csv` | CSV | 280.425 | `9d5071d8e8cc186470f58b742901e265f1507c911f8115082494b5612bbf9265` |
| `SP_Campinas_SERVIDAO_ADMINISTRATIVA.csv` | CSV | 122.442 | `2fb0656632fc441e6a4aa15780d5ac354b80e579c945b7350db861e6c2a40324` |
| `SP_Campinas_USO_RESTRITO.csv` | CSV | 19.171 | `fd6449e4bff41ee1f48799240d98a21ffc5ac50892daebb0f4a5517a369b2f92` |
| `SP_Campinas_VEGETACAO_NATIVA.csv` | CSV | 309.630 | `a79c7147583db807a9dfb1cc8a971007a223958d734e4d01657efc8ad5e75864` |

**Totais verificados no ambiente de integração PostGIS 3.4:**
- **Conjuntos migrados e validados:** 25 (9 CSVs + 8 camadas geométricas `MULTIPOLYGON` EPSG:4326 + 8 tabelas `DICIONARIO`).
- **Registros totais:** 40.010 (21.223 CSV + 18.723 feições geométricas + 64 dicionário).
- **Integridade espacial:** 0 geometrias nulas nas camadas espaciais, SRID `4326` preservado, índice GiST `car_features_geom_gist` presente, consultas `ST_Intersects` e `cod_imovel` validadas.

---

## 4. Medições de Desempenho

Benchmark realizado em `sp_campinas_app_app` (8.861 polígonos `MULTIPOLYGON`, GeoPackage de 32,4 MB) contra PostgreSQL 16 + PostGIS 3.4:

| Método | Tamanho do lote | Transferência (s) | Publicação + Índices (s) | Analyze (s) | Verificação (s) | Total (s) | Velocidade (reg/min) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `executemany` | 500 | 2,437 | 1,720 | 0,193 | 0,666 | 5,404 | 218.161,7 |
| `copy` | 100 | 6,525 | 2,533 | 0,729 | 0,493 | 10,735 | 81.483,0 |
| `copy` | 250 | 4,344 | 1,293 | 0,188 | 0,491 | 6,726 | 122.386,7 |
| `copy` | 500 | 4,553 | 1,300 | 0,220 | 0,498 | 7,274 | 116.776,5 |
| `copy` | 1.000 | 3,373 | 1,275 | 0,216 | 0,513 | 6,471 | 157.636,3 |

Equilíbrio recomendado: `--batch-size 500` com limite de `8 MiB` por lote, preservando memória previsível para polígonos extensos (como `HIDROGRAFIA`, até 2,23 MB por feição) e granularidade adequada para retomada.

---

## 5. Testes Automatizados Executados

Suíte completa executada com `CAR_ACESSO_REAL_GPKG` e `CAR_ACESSO_POSTGRES_DSN` (PostgreSQL 16 + PostGIS 3.4):

- `pytest -v`: **21 passed, 0 failed** (`tests/test_api.py`, `tests/test_migration_progress.py`, `tests/test_migration_resume.py`, `tests/test_migration_integrity.py`, `tests/test_postgis_adapter.py`).
- `node --check` no JavaScript de `app/static/index.html`: **aprovado**.
- `Parser::ParseFile` em PowerShell 5.1 e PowerShell 7 nos 5 scripts `.ps1`: **0 erros**.
- Execução completa de `.\scripts\migrar-campinas.ps1` + `.\scripts\verificar-migracao.ps1 -SkipOnlineApi` contra PostGIS 3.4: **aprovada** (25/25 conjuntos, 40.010 registros).

---

## 6. Pendências para Execução Final no Ambiente Remoto

- A migração real para o banco remoto do Supabase (`qupecgprlwhffbbpuonn`) e a validação final da API/interface na Vercel (`https://inovacar-proposta-tecnica.vercel.app`) **dependem da configuração local da credencial** (`CAR_ACESSO_POSTGRES_DSN` / `POSTGRES_URL_NON_POOLING` em `prototype/car-acesso/.env` ou variável de ambiente na estação Windows do operador, sem compartilhar senhas em chat).
- Após configurar o `.env` local e publicar as atualizações na Vercel, o operador deve executar:
  1. `.\scripts\migrar-campinas.ps1`
  2. `.\scripts\verificar-migracao.ps1`
