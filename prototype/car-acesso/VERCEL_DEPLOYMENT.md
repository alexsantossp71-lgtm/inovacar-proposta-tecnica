# Implantação do CAR Acesso na Vercel

## Arquitetura

- Vercel: interface web e API FastAPI em Python Functions.
- PostgreSQL/PostGIS: banco persistente conectado por `CAR_ACESSO_POSTGRES_DSN` (ou `POSTGRES_URL_NON_POOLING` / `POSTGRES_URL`).
- Estação local Windows: preparação em DuckDB e transferência controlada para PostGIS.
- O DuckDB permanece apenas como ferramenta local/temporária de ingestão e migração. Não é usado como banco persistente na Vercel.

## 1. Configurar o projeto Vercel

Importe o repositório `alexsantossp71-lgtm/inovacar-proposta-tecnica`.

Em **Settings → General**:
- Root Directory: `prototype/car-acesso`
- Framework Preset: `Other` (ou `FastAPI`)
- Build Command: deixar vazio/padrão.
- Output Directory: deixar vazio/padrão.
- Install Command: `pip install -r requirements.txt` (se a Vercel solicitar).

Em **Settings → Git**:
- Production Branch: `main`

O arquivo `pyproject.toml` define `[tool.vercel] entrypoint = "app.main:app"`.

## 2. Criar PostgreSQL com PostGIS

Use um PostgreSQL gerenciado que ofereça explicitamente a extensão PostGIS. A integração pode ser iniciada pelo Marketplace da Vercel, mas confirme que o banco contratado realmente disponibiliza PostGIS antes de prosseguir.

No painel do provedor:
1. Crie o banco de dados.
2. Habilite a extensão PostGIS.
3. Copie a string de conexão PostgreSQL com SSL (`sslmode=require`).
4. Não coloque a string em arquivos do GitHub nem no código.

O aplicativo usa as tabelas `car_datasets`, `car_features`, `car_features_staging` e `car_migration_checkpoints`, criadas por `app.postgis.initialize()` durante a migração. No startup da Vercel, `ensure_schema_if_missing()` evita executar DDL bloqueante quando o esquema já existe.

## 3. Variáveis de ambiente da Vercel

Em **Project → Settings → Environment Variables**, configure para Production e Preview:

| Nome | Valor |
|---|---|
| `CAR_ACESSO_BACKEND` | `postgis` |
| `CAR_ACESSO_POSTGRES_DSN` | Opcional quando a integração Supabase já fornece `POSTGRES_URL_NON_POOLING` ou `POSTGRES_URL`; se definida, tem prioridade. |

Não use `POSTGRES_HOST_AUTH_METHOD=trust` em produção. Não exponha a string de conexão.

A integração Supabase da Vercel já sincroniza `POSTGRES_URL_NON_POOLING` e `POSTGRES_URL`. O backend prioriza `CAR_ACESSO_POSTGRES_DSN`, depois `POSTGRES_URL_NON_POOLING`, depois `POSTGRES_URL`; não é necessário copiar a senha para outra variável. Se alterar variáveis, faça um novo deployment.

## 4. Preparar migração de dados (estação Windows local)

A migração é uma operação separada do deployment e deve ser executada preferencialmente a partir de um computador Windows com os scripts em `prototype/car-acesso/scripts/` (consulte [`docs/manual-migracao-windows.md`](docs/manual-migracao-windows.md)):

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\instalar-migrador.ps1
.\scripts\migrar-campinas.ps1
.\scripts\verificar-migracao.ps1
```

Esse fluxo:
- baixa e valida SHA-256 dos arquivos (incluindo `SP_Campinas_APP.gpkg` no Release `dados-car-campinas-v1`);
- prepara o DuckDB local uma única vez por versão;
- transfere em lotes via `COPY` binário para `car_features_staging` com retomada segura (`.\scripts\retomar-migracao.ps1`);
- publica cada conjunto atomicamente em `car_datasets` e `car_features` sem apagar a versão publicada antes da confirmação integral;
- executa conferência independente de contagens, atributos, geometrias e consultas na API.

O workflow `.github/workflows/car-acesso-migrate-postgis.yml` permanece disponível apenas como alternativa manual opcional, utilizando o mesmo módulo `app.migrate_postgis` otimizado.

## 5. Testes após o deployment

Abra:
- `https://SEU-DOMINIO/api/v1/health`
- `https://SEU-DOMINIO/api/v1/catalog`
- `https://SEU-DOMINIO/api/v1/postgis/health`
- `https://SEU-DOMINIO/api/v1/postgis/catalog`
- `https://SEU-DOMINIO/docs`

O health deve informar `status: ok`, `backend: postgis` e a versão PostGIS. O catálogo deve listar os 25 conjuntos importados de Campinas. A interface deve carregar os temas, permitir filtros, consulta, busca por `cod_imovel`, mapa e exportação CSV.

## Limitações e segurança

- A aplicação ainda é um protótipo de consulta; antes de abrir ao público, implemente autenticação, autorização, rate limiting, auditoria, política de exportação e revisão jurídica das licenças.
- A Vercel Functions é serverless; não use armazenamento local para dados persistentes nem tente importar GeoPackages grandes durante uma requisição HTTP.
- Não habilite acesso público irrestrito ao banco. Permita conexão com TLS (`sslmode=require`) e proteja credenciais em variáveis de ambiente ou `.env` local ignorado pelo Git.
