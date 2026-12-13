[CmdletBinding()]
param(
    [string]$Dataset = "",
    [string]$ApiBaseUrl = "https://inovacar-proposta-tecnica.vercel.app",
    [switch]$SkipOnlineApi,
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
        throw "DSN PostgreSQL nao configurada."
    }
    Request-CarDsnInteractive -ProjectRoot $ProjectRoot
}

Write-Host "=================================================="
Write-Host "INOVACAR - VERIFICACAO DE INTEGRIDADE E API"
Write-Host "=================================================="

$EffReportPath = if ($ReportPath) { $ReportPath } else { Join-Path $ProjectRoot "data\verificacao-migracao.json" }
$VerifyArgs = @("-m", "app.migrate_postgis", "--verify-only", "--report-json", $EffReportPath)
if ($Dataset) { $VerifyArgs += @("--dataset", $Dataset) }

Write-Host "[1/2] Conferindo totais DuckDB x PostGIS, catalogo, atributos e geometrias..."
& $VenvPython @VerifyArgs
if ($LASTEXITCODE -ne 0) {
    Write-Host "[X] Falha na verificacao de integridade do banco PostGIS."
    exit 1
}
Write-Host "[OK] Verificacao de integridade PostGIS aprovada."

if (-not $SkipOnlineApi) {
    Write-Host ""
    Write-Host "[2/2] Validando endpoints online em $ApiBaseUrl ..."
    $OnlineCheckScript = @'
import json, sys, urllib.parse, httpx

base = sys.argv[1].rstrip("/")
client = httpx.Client(timeout=25.0)
results = {}

for path in ["/api/v1/health", "/api/v1/postgis/health", "/api/v1/postgis/catalog"]:
    r = client.get(base + path)
    results[path] = {"status": r.status_code}
    if r.status_code != 200:
        raise SystemExit(f"Falha em {path}: HTTP {r.status_code} - {r.text[:200]}")
    data = r.json()
    if path == "/api/v1/postgis/catalog":
        datasets = data.get("datasets") or []
        results[path]["datasets_count"] = len(datasets)
        if not datasets:
            raise SystemExit("Catalogo PostGIS online retornou vazio.")

catalog = client.get(base + "/api/v1/postgis/catalog").json()["datasets"]
app_ds = next((d for d in catalog if d["dataset_id"] == "sp_campinas_app_app"), catalog[0])
ds_id = app_ds["dataset_id"]

q = client.post(base + "/api/v1/postgis/query", json={
    "dataset_id": ds_id,
    "filters": {"municipio": "Campinas"} if any(c.get("name") == "municipio" for c in app_ds.get("columns", [])) else {},
    "limit": 5,
    "offset": 0,
})
if q.status_code != 200:
    raise SystemExit(f"Falha em /api/v1/postgis/query: HTTP {q.status_code} - {q.text[:200]}")
qp = q.json()
results["/api/v1/postgis/query"] = {"status": q.status_code, "total": qp.get("total"), "records": len(qp.get("records", []))}

if app_ds.get("geometry_column"):
    gj = client.post(base + "/api/v1/postgis/geojson", json={
        "dataset_id": ds_id,
        "bbox": [-47.2, -23.1, -46.8, -22.7],
        "limit": 5,
    })
    if gj.status_code != 200:
        raise SystemExit(f"Falha em /api/v1/postgis/geojson: HTTP {gj.status_code} - {gj.text[:200]}")
    gjp = gj.json()
    results["/api/v1/postgis/geojson"] = {"status": gj.status_code, "total": gjp.get("total"), "features": len(gjp.get("features", []))}

sample_code = None
for rec in qp.get("records", []):
    if rec.get("cod_imovel"):
        sample_code = rec["cod_imovel"]
        break
if sample_code:
    rel = client.get(base + "/api/v1/postgis/related/" + urllib.parse.quote(sample_code, safe=""))
    if rel.status_code != 200:
        raise SystemExit(f"Falha em /api/v1/postgis/related: HTTP {rel.status_code}")
    relp = rel.json()
    results["/api/v1/postgis/related"] = {"status": rel.status_code, "datasets_found": relp.get("datasets_found")}

exp = client.post(base + "/api/v1/postgis/export.csv", json={
    "dataset_id": ds_id,
    "filters": {"cod_imovel": sample_code} if sample_code else {},
    "limit": 5,
})
if exp.status_code != 200:
    raise SystemExit(f"Falha em /api/v1/postgis/export.csv: HTTP {exp.status_code}")
results["/api/v1/postgis/export.csv"] = {"status": exp.status_code, "bytes": len(exp.content)}

print(json.dumps(results, ensure_ascii=False, indent=2))
'@
    $OnlineCheckScript | & $VenvPython - $ApiBaseUrl
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[X] Falha na validacao da API online."
        exit 1
    }
    Write-Host "[OK] API online validada com sucesso."
}

exit 0

