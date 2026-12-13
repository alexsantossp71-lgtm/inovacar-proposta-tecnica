Set-StrictMode -Version Latest

function Get-CarProjectRoot {
    return (Split-Path -Parent $PSScriptRoot)
}

function Test-PythonCandidate {
    param([string]$ExePath, [string[]]$PrefixArgs = @())
    if ([string]::IsNullOrWhiteSpace($ExePath)) {
        return $null
    }
    try {
        $Args = @($PrefixArgs + @("-c", "import sys; print(f'{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}')"))
        $Out = & $ExePath @Args 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $Out) {
            return $null
        }
        $VerText = ($Out | Select-Object -First 1).ToString().Trim()
        if ($VerText -match '^(\d+)\.(\d+)\.(\d+)') {
            $Maj = [int]$Matches[1]
            $Min = [int]$Matches[2]
            if (($Maj -gt 3) -or (($Maj -eq 3) -and ($Min -ge 11))) {
                $ResolvedExe = & $ExePath @($PrefixArgs + @("-c", "import sys; print(sys.executable)")) 2>$null
                if ($LASTEXITCODE -eq 0 -and $ResolvedExe) {
                    return @{
                        Executable = ($ResolvedExe | Select-Object -First 1).ToString().Trim()
                        Version    = $VerText
                    }
                }
            }
        }
    }
    catch {
        return $null
    }
    return $null
}

function Find-Python311Plus {
    param([string]$ProjectRoot)

    $VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (Test-Path $VenvPython) {
        $Found = Test-PythonCandidate -ExePath $VenvPython
        if ($Found) { return $Found }
    }

    $PyCmd = Get-Command "py" -ErrorAction SilentlyContinue
    if ($PyCmd) {
        foreach ($Tag in @("-3.13", "-3.12", "-3.11", "-3")) {
            $Found = Test-PythonCandidate -ExePath $PyCmd.Source -PrefixArgs @($Tag)
            if ($Found) { return $Found }
        }
    }

    foreach ($Name in @("python", "python3")) {
        $Cmd = Get-Command $Name -ErrorAction SilentlyContinue
        if ($Cmd) {
            $Found = Test-PythonCandidate -ExePath $Cmd.Source
            if ($Found) { return $Found }
        }
    }

    $SearchRoots = @(
        (Join-Path $env:LocalAppData "Programs\Python"),
        "C:\Program Files",
        (Join-Path $env:APPDATA "uv\python"),
        (Join-Path $env:LocalAppData "uv\python")
    )
    foreach ($Root in $SearchRoots) {
        if (-not (Test-Path $Root)) { continue }
        $Candidates = Get-ChildItem -Path $Root -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match 'Python3(1[1-9]|[2-9]\d)|cpython-3\.(1[1-9]|[2-9]\d)' } |
            Sort-Object Name -Descending
        foreach ($Dir in $Candidates) {
            $Exe = Join-Path $Dir.FullName "python.exe"
            if (Test-Path $Exe) {
                $Found = Test-PythonCandidate -ExePath $Exe
                if ($Found) { return $Found }
            }
        }
    }
    return $null
}

function Get-VenvPython {
    param([string]$ProjectRoot)
    $VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $VenvPython)) {
        throw "Ambiente virtual nao encontrado. Execute primeiro: .\scripts\instalar-migrador.ps1"
    }
    return $VenvPython
}

function Import-CarEnvFile {
    param([string]$ProjectRoot)
    $EnvPath = Join-Path $ProjectRoot ".env"
    if (-not (Test-Path $EnvPath)) {
        return $null
    }
    $Lines = Get-Content -Path $EnvPath -Encoding UTF8
    foreach ($Raw in $Lines) {
        $Line = $Raw.Trim()
        if ([string]::IsNullOrWhiteSpace($Line) -or $Line.StartsWith("#")) {
            continue
        }
        if ($Line.StartsWith("export ")) {
            $Line = $Line.Substring(7).Trim()
        }
        $Eq = $Line.IndexOf("=")
        if ($Eq -lt 1) { continue }
        $Key = $Line.Substring(0, $Eq).Trim()
        $Val = $Line.Substring($Eq + 1).Trim()
        if (($Val.Length -ge 2) -and ((($Val.StartsWith('"')) -and ($Val.EndsWith('"'))) -or (($Val.StartsWith("'")) -and ($Val.EndsWith("'"))))) {
            $Val = $Val.Substring(1, $Val.Length - 2)
        }
        if ([string]::IsNullOrWhiteSpace($Key) -or ($Val -eq "[SENSITIVE]")) {
            continue
        }
        $Existing = [Environment]::GetEnvironmentVariable($Key, "Process")
        if ([string]::IsNullOrWhiteSpace($Existing)) {
            [Environment]::SetEnvironmentVariable($Key, $Val, "Process")
        }
    }
    return $EnvPath
}

function Get-ActiveDsnEnvName {
    foreach ($Name in @("CAR_ACESSO_POSTGRES_DSN", "POSTGRES_URL_NON_POOLING", "POSTGRES_URL", "DATABASE_URL")) {
        $Val = [Environment]::GetEnvironmentVariable($Name, "Process")
        if (-not [string]::IsNullOrWhiteSpace($Val) -and ($Val -ne "[SENSITIVE]")) {
            return $Name
        }
    }
    return $null
}

function Set-RestrictedEnvFileAcl {
    param([string]$FilePath)
    try {
        $Identity = "$($env:USERNAME)"
        & icacls.exe $FilePath /inheritance:r /grant:r "${Identity}:(R,W)" 2>$null | Out-Null
    }
    catch {
        # Best effort ACL hardening on Windows
    }
}

function Save-DsnToLocalEnv {
    param(
        [string]$ProjectRoot,
        [string]$DsnValue
    )
    $EnvPath = Join-Path $ProjectRoot ".env"
    $Lines = @()
    if (Test-Path $EnvPath) {
        $Lines = Get-Content -Path $EnvPath -Encoding UTF8 | Where-Object { $_ -notmatch '^\s*CAR_ACESSO_POSTGRES_DSN\s*=' }
    }
    else {
        $Lines = @(
            "CAR_ACESSO_DB_PATH=./data/car_acesso.duckdb",
            "CAR_ACESSO_MAX_PAGE_SIZE=500",
            "CAR_ACESSO_MAX_EXPORT_ROWS=50000"
        )
    }
    $Lines += "CAR_ACESSO_POSTGRES_DSN=$DsnValue"
    Set-Content -Path $EnvPath -Value $Lines -Encoding UTF8
    Set-RestrictedEnvFileAcl -FilePath $EnvPath
    return $EnvPath
}

function Request-CarDsnInteractive {
    param([string]$ProjectRoot)
    Write-Host ""
    Write-Host "[i] Nenhuma DSN PostgreSQL encontrada nas variaveis de ambiente ou em .env."
    Write-Host "[i] Ordem de prioridade: CAR_ACESSO_POSTGRES_DSN -> POSTGRES_URL_NON_POOLING -> POSTGRES_URL"
    Write-Host "[i] Dica Supabase (redes IPv4 Windows): prefira a URI de Session Pooler (porta 5432, sslmode=require)."
    Write-Host "[i] A entrada sera ocultada e nunca sera exibida em logs."

    $Secure = Read-Host "Informe a string de conexao PostgreSQL (ou Enter para cancelar)" -AsSecureString
    $Ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Secure)
    try {
        $Plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto($Ptr)
    }
    finally {
        if ($Ptr -ne [IntPtr]::Zero) {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($Ptr)
        }
    }

    if ([string]::IsNullOrWhiteSpace($Plain)) {
        throw "Operacao cancelada: DSN PostgreSQL nao informada."
    }
    if (-not (($Plain.StartsWith("postgresql://")) -or ($Plain.StartsWith("postgres://")))) {
        throw "Formato de DSN invalido. Utilize URI iniciando com postgresql:// ou postgres://."
    }

    [Environment]::SetEnvironmentVariable("CAR_ACESSO_POSTGRES_DSN", $Plain, "Process")
    $SaveChoice = Read-Host "Deseja salvar no arquivo local protegido .env (ignorado pelo Git)? [S/N]"
    if ($SaveChoice -match '^(s|sim|y|yes)$') {
        $SavedPath = Save-DsnToLocalEnv -ProjectRoot $ProjectRoot -DsnValue $Plain
        Write-Host "[OK] Configuracao salva localmente em: $SavedPath"
    }
    $Plain = $null
}

function Format-NumberBr {
    param([double]$Value)
    return ([math]::Round($Value, 0)).ToString("N0", [System.Globalization.CultureInfo]::GetCultureInfo("pt-BR"))
}

function Format-DurationText {
    param([double]$Seconds)
    if ($Seconds -lt 60) {
        return "$([math]::Round($Seconds, 1)) s"
    }
    $Mins = [math]::Floor($Seconds / 60)
    $Secs = [math]::Round($Seconds % 60, 0)
    return "$Mins min $Secs s"
}

function Show-MigrationDashboard {
    param(
        [string]$DatasetName,
        [int64]$Committed,
        [int64]$Expected,
        [double]$Percent,
        [double]$RateRpm,
        [double]$ElapsedSec,
        [string]$FilesState,
        [string]$IntegrityState,
        [string]$DuckdbState,
        [string]$PostgisState,
        [string]$TransferState,
        [int64]$OverallCommitted,
        [int64]$OverallExpected,
        [double]$OverallPercent
    )
    $CommittedTxt = Format-NumberBr $Committed
    $ExpectedTxt = Format-NumberBr $Expected
    $RateTxt = Format-NumberBr $RateRpm
    $ElapsedTxt = Format-DurationText $ElapsedSec
    $OverCommTxt = Format-NumberBr $OverallCommitted
    $OverExpTxt = Format-NumberBr $OverallExpected

    Write-Host ""
    Write-Host "=================================================="
    Write-Host "INOVACAR - MIGRADOR DE DADOS CAR"
    Write-Host "=================================================="
    Write-Host "Origem: Campinas"
    Write-Host "Destino: Supabase PostgreSQL / PostGIS"
    Write-Host ""
    Write-Host "[1/6] Verificando arquivos ............ $FilesState"
    Write-Host "[2/6] Validando integridade ........... $IntegrityState"
    Write-Host "[3/6] Preparando DuckDB ............... $DuckdbState"
    Write-Host "[4/6] Conectando ao PostGIS ........... $PostgisState"
    Write-Host "[5/6] Transferindo dados .............. $TransferState"
    Write-Host ""
    Write-Host "Conjunto: $DatasetName"
    Write-Host "Registros confirmados: $CommittedTxt"
    Write-Host "Total esperado:        $ExpectedTxt"
    Write-Host "Progresso conjunto:    $Percent%"
    Write-Host "Progresso geral:       $OverCommTxt / $OverExpTxt ($OverallPercent%)"
    Write-Host "Velocidade:            $RateTxt registros/min"
    Write-Host "Tempo decorrido:       $ElapsedTxt"
    Write-Host "=================================================="
}

function Invoke-MigratorWithDashboard {
    param(
        [string]$PythonExe,
        [string[]]$ModuleArgs
    )
    $FilesState = "PENDENTE"
    $IntegrityState = "PENDENTE"
    $DuckdbState = "PENDENTE"
    $PostgisState = "PENDENTE"
    $TransferState = "PENDENTE"
    $LastPrint = [DateTime]::MinValue

    $FullArgs = @("-u", "-m", "app.migrate_postgis", "--json-progress") + $ModuleArgs
    $OutputBuffer = New-Object System.Collections.Generic.List[string]

    & $PythonExe @FullArgs 2>&1 | ForEach-Object {
        $Line = $_.ToString()
        $Trimmed = $Line.Trim()
        if ($Trimmed.StartsWith("{") -and $Trimmed.EndsWith("}")) {
            try {
                $Evt = $Trimmed | ConvertFrom-Json
                if ($Evt.PSObject.Properties.Name -contains "event") {
                    switch ($Evt.event) {
                        "file_verified" {
                            $FilesState = "$($Evt.index)/$($Evt.total_files)"
                            $IntegrityState = "$($Evt.index)/$($Evt.total_files)"
                            if ($Evt.index -eq $Evt.total_files) {
                                $FilesState = "OK"
                                $IntegrityState = "OK"
                                Write-Host "[1/6] Verificando arquivos ............ OK"
                                Write-Host "[2/6] Validando integridade ........... OK"
                            }
                        }
                        "duckdb_prepared" {
                            $DuckdbState = "$($Evt.index)/$($Evt.total_files)"
                            if ($Evt.index -eq $Evt.total_files) {
                                $DuckdbState = "OK"
                                Write-Host "[3/6] Preparando DuckDB ............... OK"
                            }
                        }
                        "connection_checked" {
                            $FilesState = "OK"
                            $IntegrityState = "OK"
                            $DuckdbState = "OK"
                            $PostgisState = "OK"
                            Write-Host "[4/6] Conectando ao PostGIS ........... OK (PostgreSQL $($Evt.postgresql_version) / $($Evt.host):$($Evt.port))"
                        }
                        "dataset_skipped" {
                            Write-Host "[i] Conjunto $($Evt.dataset_id): ja publicado ($($Evt.committed_rows) registros) - pulado."
                        }
                        "batch_committed" {
                            $TransferState = "EM ANDAMENTO"
                            $Now = [DateTime]::UtcNow
                            $IsLast = ($Evt.committed_rows -ge $Evt.expected_rows)
                            if ($IsLast -or (($Now - $LastPrint).TotalSeconds -ge 2)) {
                                $LastPrint = $Now
                                Show-MigrationDashboard `
                                    -DatasetName $Evt.dataset_id `
                                    -Committed ([int64]$Evt.committed_rows) `
                                    -Expected ([int64]$Evt.expected_rows) `
                                    -Percent ([double]$Evt.percent) `
                                    -RateRpm ([double]$Evt.rate_rows_per_min) `
                                    -ElapsedSec ([double]$Evt.elapsed_seconds) `
                                    -FilesState $FilesState `
                                    -IntegrityState $IntegrityState `
                                    -DuckdbState $DuckdbState `
                                    -PostgisState $PostgisState `
                                    -TransferState $TransferState `
                                    -OverallCommitted ([int64]$Evt.overall_committed) `
                                    -OverallExpected ([int64]$Evt.overall_expected) `
                                    -OverallPercent ([double]$Evt.overall_percent)
                            }
                        }
                        "dataset_published" {
                            Write-Host "[OK] Publicado $($Evt.dataset_id): $($Evt.rows_published) registros (swap: $($Evt.publish_seconds)s, analyze: $($Evt.analyze_seconds)s)"
                        }
                    }
                    return
                }
            }
            catch {
                # Not an event line; keep in output buffer
            }
        }
        $OutputBuffer.Add($Line)
    }

    $Code = $LASTEXITCODE
    return @{
        ExitCode = $Code
        Output   = ($OutputBuffer -join "`n")
    }
}

