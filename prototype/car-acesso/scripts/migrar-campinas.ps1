[CmdletBinding()]
param(
    [ValidateRange(1, 10000)]
    [int]$BatchSize = 500,
    [ValidateSet("copy", "executemany")]
    [string]$Method = "copy",
    [string]$Dataset = "",
    [switch]$SkipPrepare,
    [switch]$ForcePrepare,
    [switch]$ForceMigrate,
    [switch]$NonInteractive,
    [string]$ReportPath = ""
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "_comum.ps1")

$ProjectRoot = Get-CarProjectRoot
Set-Location $ProjectRoot
$VenvPython = Get-VenvPython -ProjectRoot $ProjectRoot
$env:CAR_ACESSO_DB_PATH = Join-Path $ProjectRoot "data\car_acesso.duckdb"
Import-CarEnvFile -ProjectRoot $ProjectRoot | Out-Null

if (-not (Get-ActiveDsnEnvName)) {
    if ($NonInteractive) {
        throw "DSN PostgreSQL nao configurada (CAR_ACESSO_POSTGRES_DSN / POSTGRES_URL_NON_POOLING)."
    }
    Request-CarDsnInteractive -ProjectRoot $ProjectRoot
}

$EffReportPath = if ($ReportPath) { $ReportPath } else { Join-Path $ProjectRoot "data\ultimo-relatorio-migracao.json" }
$ArgsList = @("--batch-size", "$BatchSize", "--method", $Method, "--report-json", $EffReportPath)
if ($Dataset) { $ArgsList += @("--dataset", $Dataset) }
if ($SkipPrepare) { $ArgsList += "--skip-prepare" }
if ($ForcePrepare) { $ArgsList += "--force-prepare" }
if ($ForceMigrate) { $ArgsList += "--force-migrate" }

Write-Host "[i] Iniciando migracao local -> Supabase PostgreSQL/PostGIS (lote=$BatchSize, metodo=$Method)"
Write-Host "[i] Pressione Ctrl+C para interromper com seguranca apos o lote atual."

$Result = Invoke-MigratorWithDashboard -PythonExe $VenvPython -ModuleArgs $ArgsList
if ($Result.ExitCode -eq 130) {
    Write-Host ""
    Write-Host "[!] Migracao interrompida de forma controlada. Lotes confirmados foram preservados."
    Write-Host "[i] Para retomar exatamente do ponto parado, execute:"
    Write-Host "    .\scripts\retomar-migracao.ps1 -BatchSize $BatchSize -Method $Method"
    exit 130
}
if ($Result.ExitCode -ne 0) {
    Write-Host $Result.Output
    Write-Host "[X] Falha na migracao (codigo $($Result.ExitCode))."
    Write-Host "[i] Voce pode tentar retomar sem duplicacoes com: .\scripts\retomar-migracao.ps1"
    exit $Result.ExitCode
}

Write-Host ""
Write-Host "[6/6] Validando migracao e gerando relatorio... OK"
Write-Host "[OK] Migracao concluida com sucesso. Relatorio salvo em: $EffReportPath"
Write-Host "[i] Execute .\scripts\verificar-migracao.ps1 para conferir banco e API online."
exit 0

