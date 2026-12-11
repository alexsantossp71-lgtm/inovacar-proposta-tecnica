$ErrorActionPreference = "Stop"

$ProjectRoot = $PSScriptRoot
$CsvDirectory = Join-Path $ProjectRoot "data\originais\csv"
$GpkgDirectory = Join-Path $ProjectRoot "data\originais\cpkg"
$AppGpkg = Join-Path $GpkgDirectory "SP_Campinas_APP.gpkg"
$AppGpkgUrl = "https://github.com/alexsantossp71-lgtm/inovacar-proposta-tecnica/releases/download/dados-car-campinas-v1/SP_Campinas_APP.gpkg"
$ExpectedSha256 = "3ada9602c0d949ee81c17ef0202738eb170756c5236781a09807b1a832a7aee9"

Set-Location $ProjectRoot

if (-not (Test-Path $CsvDirectory)) {
    throw "Pasta de CSV não encontrada: $CsvDirectory"
}
New-Item -ItemType Directory -Force -Path $GpkgDirectory | Out-Null

if (-not (Test-Path $AppGpkg)) {
    $DownloadTemp = "$AppGpkg.download"
    if (Test-Path $DownloadTemp) { Remove-Item -Force $DownloadTemp }
    Write-Host "Baixando GeoPackage APP publicado no GitHub Release..."
    Invoke-WebRequest -Uri $AppGpkgUrl -OutFile $DownloadTemp
    $DownloadedSha256 = (Get-FileHash -Algorithm SHA256 -Path $DownloadTemp).Hash.ToLowerInvariant()
    if ($DownloadedSha256 -ne $ExpectedSha256) {
        Remove-Item -Force $DownloadTemp
        throw "SHA-256 do download não confere. Arquivo temporário removido; importação cancelada."
    }
    Move-Item -Force $DownloadTemp $AppGpkg
}

$ActualSha256 = (Get-FileHash -Algorithm SHA256 -Path $AppGpkg).Hash.ToLowerInvariant()
if ($ActualSha256 -ne $ExpectedSha256) {
    throw "SHA-256 do GeoPackage APP não confere. Verifique o arquivo local; importação cancelada."
}
Write-Host "Integridade do GeoPackage APP confirmada."

$Files = @()
$Files += Get-ChildItem -File -Path $CsvDirectory | Where-Object { $_.Extension -in ".csv", ".txt" }
$Files += Get-ChildItem -File -Path $GpkgDirectory | Where-Object { $_.Extension -eq ".gpkg" }

if ($Files.Count -eq 0) {
    throw "Nenhum CSV ou GeoPackage encontrado para importar."
}

Write-Host "Serão importados $($Files.Count) arquivos. Cada tema será mantido em tabela independente."
foreach ($File in $Files) {
    Write-Host ""
    Write-Host "Importando: $($File.Name)"
    & python -m app.ingest $File.FullName --fonte "Consulta Pública do CAR" --url "https://consulta.car.gov.br/" --licenca "Pendente de confirmação pelo responsável pelo conjunto" --versao "Campinas / arquivos locais e Release dados-car-campinas-v1"
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao importar $($File.Name). Os conjuntos já importados permanecem no banco."
    }
}

Write-Host ""
Write-Host "Importação concluída."
Write-Host "Banco DuckDB: $(Join-Path $ProjectRoot 'data\car_acesso.duckdb')"
Write-Host "Inicie a API com: uvicorn app.main:app --reload"
Write-Host "Abra: http://127.0.0.1:8000"
