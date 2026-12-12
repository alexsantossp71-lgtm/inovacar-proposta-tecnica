# Implantação do CAR Acesso na Vercel

## Arquitetura

- Vercel: interface web e API FastAPI em Python Functions.
- PostgreSQL/PostGIS: banco persistente conectado por `CAR_ACESSO_POSTGRES_DSN`.
- GitHub: código-fonte e execução controlada da migração dos arquivos geográficos.
- O DuckDB permanece apenas como ferramenta local/temporária de ingestão e migração. Não é usado como banco persistente na Vercel.

## 1. Configurar o projeto Vercel

Importe o repositório `alexsantossp71-lgtm/inovacar-proposta-tecnica`.

Em **Settings → General**:
- Root Directory: `prototype/car-acesso`
- Framework Preset: `Other`
- Build Command: deixar vazio/padrão.
- Output Directory: deixar vazio/padrão.
- Install Command: `pip install -r requirements.txt` (se a Vercel solicitar).

Em **Settings → Git**:
- Production Branch: `main`

O arquivo `vercel.json` encaminha as rotas para `api/index.py`, que expõe o FastAPI.

## 2. Criar PostgreSQL com PostGIS

Use um PostgreSQL gerenciado que ofereça explicitamente a extensão PostGIS. A integração pode ser iniciada pelo Marketplace da Vercel, mas confirme que o banco contratado realmente disponibiliza PostGIS antes de prosseguir.

No painel do provedor:
1. Crie o banco de dados.
2. Habilite a extensão PostGIS.
3. Copie a string de conexão PostgreSQL com SSL.
4. Não coloque a string em arquivos do GitHub nem no código.

O aplicativo usa tabelas `car_datasets` e `car_features`; o inicializador `app.postgis.initialize()` as cria durante a migração. O usuário de banco precisa ter permissão para criar tabelas, índices e inserir registros.

## 3. Variáveis de ambiente da Vercel

Em **Project → Settings → Environment Variables**, configure para Production e Preview:

| Nome | Valor |
|---|---|
| `CAR_ACESSO_BACKEND` | `postgis` |
| `CAR_ACESSO_POSTGRES_DSN` | Opcional quando a integração Supabase já fornece `POSTGRES_URL_NON_POOLING` ou `POSTGRES_URL`; se definida, tem prioridade. |

Não use `POSTGRES_HOST_AUTH_METHOD=trust` em produção. Não exponha a string de conexão.

A integração Supabase da Vercel já sincroniza `POSTGRES_URL_NON_POOLING` e `POSTGRES_URL`. O backend prioriza `POSTGRES_URL_NON_POOLING`, depois `POSTGRES_URL`; não é necessário copiar a senha para outra variável. Se alterar variáveis, faça um novo deployment.

## 4. Preparar migração de dados

A migração é uma operação separada do deployment. Os arquivos versionados em `data/originais/csv` e `data/originais/cpkg`, além do GeoPackage APP no Release `dados-car-campinas-v1`, são importados em um DuckDB temporário no runner do GitHub Actions e enviados em lotes para PostGIS.

No GitHub:
1. Abra **Settings → Secrets and variables → Actions**.
2. Crie o secret `CAR_ACESSO_POSTGRES_DSN` com a mesma conexão segura usada na Vercel.
3. Abra **Actions → Migrar dados Campinas para PostGIS**.
4. Clique em **Run workflow**.
5. Digite exatamente `MIGRAR` para confirmar a substituição dos conjuntos com os mesmos IDs.
6. Acompanhe o log até a etapa de conferência final.

A workflow confere SHA-256 do GeoPackage APP e compara a quantidade de registros migrados com os metadados de origem. A migração substitui atomicamente cada conjunto com o mesmo `dataset_id`; faça backup antes de repetir a operação em um banco que já contenha dados importantes.

## 5. Testes após o deployment

Abra:
- `https://SEU-DOMINIO/api/v1/health`
- `https://SEU-DOMINIO/api/v1/catalog`
- `https://SEU-DOMINIO/api/v1/postgis/health`
- `https://SEU-DOMINIO/docs`

O health deve informar `status: ok` e a versão PostGIS. O catálogo deve listar os conjuntos importados. A interface deve carregar os temas, permitir filtros, consulta, busca por `cod_imovel`, mapa e exportação CSV.

## Limitações e segurança

- A aplicação ainda é um protótipo de consulta; antes de abrir ao público, implemente autenticação, autorização, rate limiting, auditoria, política de exportação e revisão jurídica das licenças.
- A Vercel Functions é serverless; não use armazenamento local para dados persistentes nem tente importar GeoPackages grandes durante uma requisição HTTP.
- A migração de dados roda como workflow manual, fora da função web.
- O serviço não acessa APIs institucionais autenticadas do SICAR e não certifica regularidade ambiental.
- Não habilite acesso público ao banco. Permita conexão apenas pelo provedor de aplicação/migração e use TLS.
