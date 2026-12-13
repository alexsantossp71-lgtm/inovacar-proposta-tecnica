[CmdletBinding()]
param(
    [switch]$SkipDev,
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_comum.ps1")

$ProjectRoot = Get-CarProjectRoot
$RepoRoot = Split-Path -Parent (Split-Path -Parent $ProjectRoot)
Set-Location $ProjectRoot

Write-Host "=================================================="
Write-Host "INOVACAR - INSTALADOR DO MIGRADOR LOCAL (WINDOWS)"
Write-Host "=================================================="
Write-Host "Diretorio do projeto: $ProjectRoot"
Write-Host "Sem dependencia de Node.js, Docker ou PostgreSQL local."
Write-Host ""

Write-Host "[1/7] Verificando Python >= 3.11..."
$PyInfo = Find-Python311Plus -ProjectRoot $ProjectRoot
if (-not $PyInfo) {
    Write-Host "[!] Python 3.11 ou superior nao encontrado."
    Write-Host ""
    Write-Host "Como resolver no Windows:"
    Write-Host "  Opcao 1 (winget): winget install Python.Python.3.12"
    Write-Host "  Opcao 2 (site oficial): https://www.python.org/downloads/windows/"
    Write-Host "  Marque 'Add python.exe to PATH' durante a instalacao e execute este script novamente."
    exit 1
}
$PyExe = $PyInfo.Executable
$PyVer = $PyInfo.Version
Write-Host "[OK] Python encontrado: $PyVer ($PyExe)"

Write-Host "[2/7] Verificando ambiente virtual (.venv)..."
$VenvDir = Join-Path $ProjectRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[...] Criando ambiente virtual em $VenvDir ..."
    & $PyExe -m venv $VenvDir
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPython)) {
        throw "Falha ao criar ambiente virtual Python em $VenvDir."
    }
}
Write-Host "[OK] Ambiente virtual pronto: $VenvPython"

Write-Host "[3/7] Atualizando pip e instalando dependencias..."
& $VenvPython -m pip --version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    & $VenvPython -m ensurepip --upgrade
}
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "Falha ao atualizar pip." }

$Extras = if ($SkipDev) { ".[postgres]" } else { ".[dev,postgres]" }
& $VenvPython -m pip install -e $Extras
if ($LASTEXITCODE -ne 0) {
    throw "Falha ao instalar dependencias Python ($Extras)."
}
Write-Host "[OK] Dependencias instaladas ($Extras)."

Write-Host "[4/7] Preparando diretorios de trabalho..."
$Dirs = @(
    (Join-Path $ProjectRoot "data"),
    (Join-Path $ProjectRoot "data\originais\csv"),
    (Join-Path $ProjectRoot "data\originais\cpkg"),
    (Join-Path $ProjectRoot "data\logs"),
    (Join-Path $RepoRoot "docs\relatorios")
)
foreach ($Dir in $Dirs) {
    if (-not (Test-Path $Dir)) {
        New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    }
}
Write-Host "[OK] Diretorios preparados."

Write-Host "[5/7] Validando imports principais (DuckDB, Shapely, Psycopg, FastAPI)..."
& $VenvPython -c "import duckdb, shapely, pyproj, psycopg, fastapi; print('[OK] Modulos carregados com sucesso')"
if ($LASTEXITCODE -ne 0) {
    throw "Falha ao importar dependencias instaladas."
}

Write-Host "[6/7] Verificando conectividade de rede (GitHub e Vercel)..."
foreach ($HostPort in @(@("github.com", 443), @("inovacar-proposta-tecnica.vercel.app", 443))) {
    $TargetHost = $HostPort[0]
    $TargetPort = [int]$HostPort[1]
    $Net = Test-NetConnection -ComputerName $TargetHost -Port $TargetPort -WarningAction SilentlyContinue
    if ($Net.TcpTestSucceeded) {
        Write-Host "[OK] Conectividade TCP ${TargetHost}:$TargetPort ok"
    }
    else {
        Write-Host "[WARN] Nao foi possivel alcancar ${TargetHost}:$TargetPort no momento."
    }
}

Write-Host "[7/7] Verificando configuracao de conexao PostgreSQL/PostGIS..."
Import-CarEnvFile -ProjectRoot $ProjectRoot | Out-Null
$DsnVar = Get-ActiveDsnEnvName
if (-not $DsnVar -and -not $NonInteractive) {
    $ConfigureNow = Read-Host "Nenhuma DSN configurada localmente. Deseja configurar agora em .env protegido? [S/N]"
    if ($ConfigureNow -match '^(s|sim|y|yes)$') {
        Request-CarDsnInteractive -ProjectRoot $ProjectRoot
        $DsnVar = Get-ActiveDsnEnvName
    }
}

if ($DsnVar) {
    Write-Host "[i] Variavel detectada: $DsnVar"
    & $VenvPython -m app.migrate_postgis --check-connection
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] Conexao PostgreSQL/PostGIS verificada com sucesso."
    }
    else {
        Write-Host "[WARN] Falha ao testar conexao PostgreSQL. Se estiver usando db.<ref>.supabase.co em rede IPv4, utilize a URI Session Pooler (porta 5432)."
    }
}
else {
    Write-Host "[i] DSN ainda nao configurada. Antes de migrar, defina CAR_ACESSO_POSTGRES_DSN ou crie .env a partir de .env.example."
}

Write-Host ""
Write-Host "=================================================="
Write-Host "[OK] Instalacao concluida."
Write-Host "Proximos passos:"
Write-Host "  1. Migrar dados de Campinas: .\scripts\migrar-campinas.ps1"
Write-Host "  2. Retomar se interrompido:  .\scripts\retomar-migracao.ps1"
Write-Host "  3. Validar dados e API:      .\scripts\verificar-migracao.ps1"
Write-Host "=================================================="

