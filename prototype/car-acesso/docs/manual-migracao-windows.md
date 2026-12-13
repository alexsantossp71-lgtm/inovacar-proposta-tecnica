# Manual de Migração Local no Windows — CAR Acesso

Este guia descreve o processo controlado, verificável e retomável para preparar e migrar os conjuntos de dados CAR de Campinas diretamente de um computador Windows para o PostgreSQL/PostGIS remoto no Supabase, mantendo a aplicação pública hospedada na Vercel.

---

## 1. Requisitos

- **Sistema operacional:** Windows 10 ou 11 (PowerShell 5.1 ou PowerShell 7+).
- **Python:** versão **3.11 ou superior** instalada no Windows.
- **Não é necessário instalar:** Node.js, Docker ou PostgreSQL local.
- **Conectividade:** acesso HTTPS ao GitHub/Vercel e acesso TCP (porta 5432 com TLS) ao PostgreSQL remoto.

---

## 2. Instalação inicial

Abra o PowerShell na pasta `prototype\car-acesso`:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\instalar-migrador.ps1
```

O instalador realiza automaticamente:

1. Localiza Python 3.11 ou superior no sistema.
2. Cria o ambiente virtual isolado em `prototype\car-acesso\.venv`.
3. Atualiza o `pip` e instala as dependências (`duckdb`, `shapely`, `pyproj`, `psycopg`, `fastapi`, etc.).
4. Prepara os diretórios de trabalho em `data\`.
5. Testa conectividade com GitHub e Vercel.
6. Permite configurar opcionalmente a DSN PostgreSQL no arquivo local `.env` (ignorado pelo Git), com entrada mascarada e permissões restritas ao usuário atual.

---

## 3. Configuração segura da conexão PostgreSQL/PostGIS

A resolução da conexão segue a ordem de prioridade abaixo:

1. `CAR_ACESSO_POSTGRES_DSN`
2. `POSTGRES_URL_NON_POOLING`
3. `POSTGRES_URL`
4. `DATABASE_URL`

### Boas práticas de segurança

- **Nunca** cole senhas ou strings de conexão em chats, código-fonte, commits ou Issues.
- **Nunca** versione o arquivo `.env` (ele já está bloqueado no `.gitignore`).
- Utilize sempre conexão com **TLS/SSL** (`sslmode=require`, aplicado automaticamente para hosts remotos).
- **Atenção a redes IPv4 no Windows (Supabase):** o endereço direto `db.<ref>.supabase.co` pode resolver apenas IPv6 (`AAAA`). Em redes Windows somente IPv4, utilize a URI **Session Pooler** do Supabase (porta `5432`, por exemplo `aws-0-sa-east-1.pooler.supabase.com:5432`), que aceita IPv4 e suporta `COPY`, transações e tabelas temporárias da migração. Evite depender de pooler transacional na porta `6543` para cargas em lote.

### Opção A — Arquivo `.env` local

Crie `prototype\car-acesso\.env` (ou deixe o instalador criar interativamente):

```env
CAR_ACESSO_DB_PATH=./data/car_acesso.duckdb
CAR_ACESSO_POSTGRES_DSN=postgresql://USUARIO:SENHA@HOST:5432/postgres?sslmode=require
```

### Opção B — Variável de ambiente apenas na sessão atual

```powershell
$env:CAR_ACESSO_POSTGRES_DSN = Read-Host "DSN PostgreSQL"
```

---

## 4. Executar a migração de Campinas

Na pasta `prototype\car-acesso`:

```powershell
.\scripts\migrar-campinas.ps1
```

Parâmetros opcionais:

- `-BatchSize 500` — quantidade de registros por lote (padrão recomendado: `500`, equilibrado com limite de 8 MiB por lote para polígonos extensos).
- `-Method copy` — método de transferência (`copy` binário via tabela temporária ou `executemany`).
- `-Dataset sp_campinas_app_app` — migra apenas um conjunto específico.
- `-SkipPrepare` — pula a etapa de verificação/importação DuckDB quando já foi executada.
- `-ForcePrepare` / `-ForceMigrate` — força reimportação no DuckDB ou reenvio ao PostGIS mesmo para conjuntos já publicados.

### O que o migrador faz em cada etapa

1. **Verificação e download:** valida os 16 arquivos versionados no repositório e baixa `SP_Campinas_APP.gpkg` do GitHub Release com suporte a retomada HTTP `Range`, retries automáticos e verificação de tamanho + SHA-256 (`3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9`).
2. **Preparação DuckDB:** importa CSVs e GeoPackages usando `app.ingest`, mantendo `data\car_acesso.duckdb` persistente e pulando arquivos não modificados em execuções seguintes.
3. **Staging remoto seguro:** envia os lotes para `car_features_staging` usando `COPY` binário ou `executemany` em transações curtas, registrando cada lote confirmado em `car_migration_checkpoints` e em `data\migration_state.json`. Os dados atualmente publicados em `car_datasets` e `car_features` permanecem intactos durante toda a carga.
4. **Publicação atômica:** somente após confirmar 100% dos registros do conjunto na tabela de staging, substitui os registros daquele `dataset_id` em uma única transação e executa `ANALYZE`.
5. **Conferência:** compara totais DuckDB × metadados × PostGIS, atributos, SRID, validade geométrica, presença de índice GiST e consultas reais.

---

## 5. Interrupção controlada e retomada

Durante a execução de `migrar-campinas.ps1`, você pode pressionar **Ctrl+C** para interromper com segurança:

- O processo aguarda a conclusão do lote em andamento, preserva os lotes já confirmados no banco remoto e grava o estado `Interrompida` em `data\migration_state.json`.
- Nenhuma publicação parcial corrompe o catálogo ativo.

Para retomar exatamente de onde parou:

```powershell
.\scripts\retomar-migracao.ps1
```

A retomada consulta o estado real das tabelas `car_datasets`, `car_features_staging` e `car_migration_checkpoints` no PostgreSQL remoto antes de continuar (não confia apenas no JSON local), garantindo ausência de duplicações mesmo se o tamanho de lote for alterado.

---

## 6. Verificação independente e testes da API online

Após concluir a migração:

```powershell
.\scripts\verificar-migracao.ps1
```

O script executa:

1. Conferência completa entre DuckDB local, manifesto esperado de Campinas (25 conjuntos / 40.010 registros) e PostgreSQL/PostGIS remoto (contagens, colunas, nulidade, SRID, `ST_IsValid`, índice GiST e consultas espaciais / `cod_imovel`).
2. Validação da aplicação publicada na Vercel (`https://inovacar-proposta-tecnica.vercel.app`):
   - `GET /api/v1/health`
   - `GET /api/v1/postgis/health`
   - `GET /api/v1/postgis/catalog`
   - `POST /api/v1/postgis/query`
   - `POST /api/v1/postgis/geojson`
   - `GET /api/v1/postgis/related/{cod_imovel}`
   - `POST /api/v1/postgis/export.csv`

Para testar apenas o banco sem consultar a URL pública, utilize `-SkipOnlineApi`.

---

## 7. Solução de problemas comuns

- **Erro de política de execução no PowerShell:** execute `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` antes do script.
- **Python 3.10 ou anterior encontrado:** instale Python 3.12 (`winget install Python.Python.3.12`) e execute `.\scripts\instalar-migrador.ps1` novamente.
- **Falha de conexão TCP / timeout no Supabase:** confirme se a rede Windows possui IPv6; caso contrário, use a URI **Session Pooler** (porta `5432`) fornecida no painel do Supabase.
- **Queda de internet durante a carga:** o migrador tenta reconectar automaticamente por lote; se falhar após as tentativas, execute `.\scripts\retomar-migracao.ps1`.

