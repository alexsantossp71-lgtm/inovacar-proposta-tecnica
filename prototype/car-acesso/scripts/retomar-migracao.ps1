[CmdletBinding()]
param(
    [ValidateRange(1, 10000)]
    [int]$BatchSize = 500,
    [ValidateSet("copy", "executemany")]
    [string]$Method = "copy",
    [string]$Dataset = "",
    [switch]$PrepareIfNeeded,
    [switch]$NonInteractive,
    [string]$ReportPath = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_comum.ps1")

$ProjectRoot = Get-CarProjectRoot
Set-Location $ProjectRoot
$VenvPython = Get-VenvPython -ProjectRoot $ProjectRoot
$DbFile = Join-Path $ProjectRoot "data\car_acesso.duckdb"
$env:CAR_ACESSO_DB_PATH = $DbFile
Import-CarEnvFile -ProjectRoot $ProjectRoot | Out-Null

Write-Host "=================================================="
Write-Host "INOVACAR - RETOMADA SEGURA DA MIGRACAO"
Write-Host "=================================================="

& $VenvPython -m app.migrate_postgis --status
if (-not (Get-ActiveDsnEnvName)) {
    if ($NonInteractive) {
        throw "DSN PostgreSQL nao configurada (CAR_ACESSO_POSTGRES_DSN / POSTGRES_URL_NON_POOLING)."
    }
    Request-CarDsnInteractive -ProjectRoot $ProjectRoot
}

$EffReportPath = if ($ReportPath) { $ReportPath } else { Join-Path $ProjectRoot "data\ultimo-relatorio-migracao.json" }
$ArgsList = @("--resume", "--batch-size", "$BatchSize", "--method", $Method, "--report-json", $EffReportPath)
if ((Test-Path $DbFile) -and (-not $PrepareIfNeeded)) {
    $ArgsList += "--skip-prepare"
}
if ($Dataset) {
    $ArgsList += @("--dataset", $Dataset)
}

Write-Host "[i] Verificando estado real no banco remoto antes de retomar..."
$Result = Invoke-MigratorWithDashboard -PythonExe $VenvPython -ModuleArgs $ArgsList
if ($Result.ExitCode -eq 130) {
    Write-Host ""
    Write-Host "[!] Retomada interrompida novamente apos concluir o lote atual."
    Write-Host "[i] Execute .\scripts\retomar-migracao.ps1 quando desejar continuar."
    exit 130
}
if ($Result.ExitCode -ne 0) {
    Write-Host $Result.Output
    Write-Host "[X] Falha ao retomar migracao (codigo $($Result.ExitCode))."
    exit $Result.ExitCode
}

Write-Host ""
Write-Host "[OK] Migracao retomada e concluida com sucesso."
Write-Host "[i] Relatorio salvo em: $EffReportPath"
exit 0

