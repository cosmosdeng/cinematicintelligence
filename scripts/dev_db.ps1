[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "stop", "status", "restart", "psql", "init", "help")]
    [string]$Command = "start",
    [Parameter(Position = 1)]
    [string]$Database = "cinematic_intelligence",
    [int]$Port = 0
)

# Native Windows lifecycle for the CI development PostgreSQL instance.
# Uses the user-space PostgreSQL binaries under tools/pg-win/dist/pgsql/bin;
# data lives in data/db (ignored by Git). No Windows service or admin needed.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$PgBin = Join-Path $Root "tools\pg-win\dist\pgsql\bin"
$PgData = Join-Path $Root "data\db"
$LogDir = Join-Path $Root "data\logs"
$LogFile = Join-Path $LogDir "postgres.log"
if ($Port -le 0) {
    if ($env:PGPORT) { $Port = [int]$env:PGPORT } else { $Port = 5432 }
}
if ($env:PGUSER) { $PgUser = $env:PGUSER } else { $PgUser = $env:USERNAME }

function Show-Usage {
    Write-Host "Usage: scripts\dev_db.ps1 {start|stop|status|restart|init|psql} [database]"
    Write-Host "Environment overrides: PGPORT (5432), PGUSER (current Windows user)."
    Write-Host "Binaries: tools\pg-win\dist\pgsql\bin (PostgreSQL 18 Windows portable)."
}

function Assert-PgAvailable {
    if (-not (Test-Path (Join-Path $PgBin "pg_ctl.exe"))) {
        throw "Portable PostgreSQL not found at $PgBin. Download PostgreSQL 18 Windows binaries and extract pgsql\ to tools\pg-win\dist\pgsql (see docs\INSTALL_WINDOWS.md)."
    }
}

function Get-PgReady {
    & (Join-Path $PgBin "pg_isready.exe") -h 127.0.0.1 -p $Port -U $PgUser *> $null
    return ($LASTEXITCODE -eq 0)
}

function Initialize-PgData {
    Assert-PgAvailable
    $versionFile = Join-Path $PgData "PG_VERSION"
    if (Test-Path $versionFile) { return }
    if (Test-Path $PgData) {
        $existing = @(Get-ChildItem -LiteralPath $PgData -Force)
        if ($existing.Count -gt 0) {
            throw "Refusing to initialize non-empty directory without PG_VERSION: $PgData"
        }
    } else {
        New-Item -ItemType Directory -Force -Path $PgData | Out-Null
    }
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
    Write-Host "[db] initdb $PgData (user=$PgUser, UTF8, trust auth for local development)"
    & (Join-Path $PgBin "initdb.exe") -D $PgData -U $PgUser --encoding=UTF8 --locale=C --auth=trust
    if ($LASTEXITCODE -ne 0) { throw "initdb failed with exit code $LASTEXITCODE" }
}

function Ensure-Database([string]$Name) {
    $sql = "SELECT 1 FROM pg_database WHERE datname='$Name'"
    $found = & (Join-Path $PgBin "psql.exe") -h 127.0.0.1 -p $Port -U $PgUser -d postgres -tAc $sql
    if ($LASTEXITCODE -ne 0) { throw "psql failed while checking database $Name" }
    if (($found | Out-String).Trim() -ne "1") {
        Write-Host "[db] creating database $Name"
        & (Join-Path $PgBin "createdb.exe") -h 127.0.0.1 -p $Port -U $PgUser $Name
        if ($LASTEXITCODE -ne 0) { throw "createdb failed for $Name" }
    }
}

function Start-Database {
    Assert-PgAvailable
    Initialize-PgData
    $null = & (Join-Path $PgBin "pg_ctl.exe") -D $PgData status 2>&1
    if ($LASTEXITCODE -ne 0) {
        New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
        Write-Host "[db] starting PostgreSQL on 127.0.0.1:$Port"
        # Start pg_ctl via Start-Process so the long-lived postgres daemon does
        # not inherit this script's stdout/stderr pipes (which would hang tools
        # that capture the script output). Its server log is $LogFile.
        $ctlOut = Join-Path $LogDir "pg_ctl_start.out.log"
        $ctlErr = Join-Path $LogDir "pg_ctl_start.err.log"
        $ctlArgs = "-D `"$PgData`" -l `"$LogFile`" -o `"-p $Port`" start"
        $ctl = Start-Process -FilePath (Join-Path $PgBin "pg_ctl.exe") -ArgumentList $ctlArgs `
            -RedirectStandardOutput $ctlOut -RedirectStandardError $ctlErr -WindowStyle Hidden -PassThru
        # Process.WaitForExit waits only for pg_ctl itself. Start-Process -Wait
        # would also wait for the long-lived postgres children.
        $ctl.WaitForExit()
        # ExitCode can be null on Windows PowerShell for a Start-Process
        # object until refreshed; null is not failure (readiness is checked below).
        $ctlExit = $ctl.ExitCode
        if ($null -ne $ctlExit -and $ctlExit -ne 0) {
            if (Test-Path $ctlErr) { Get-Content -LiteralPath $ctlErr -Tail 20 | Write-Host }
            throw "pg_ctl start failed; see $LogFile"
        }
    } else {
        Write-Host "[db] PostgreSQL already running on port $Port"
    }
    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        if (Get-PgReady) { $ready = $true; break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) { throw "PostgreSQL did not become ready; see $LogFile" }
    Ensure-Database "cinematic_intelligence"
    Ensure-Database "cinematic_intelligence_test"
    Write-Host "[db] ready on 127.0.0.1:$Port (user=$PgUser)"
}

function Stop-Database {
    Assert-PgAvailable
    if (-not (Test-Path (Join-Path $PgData "PG_VERSION"))) {
        Write-Host "[db] not initialized"
        return
    }
    $null = & (Join-Path $PgBin "pg_ctl.exe") -D $PgData status 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[db] not running"
        return
    }
    & (Join-Path $PgBin "pg_ctl.exe") -D $PgData stop -m fast
    if ($LASTEXITCODE -ne 0) { throw "pg_ctl stop failed" }
    Write-Host "[db] stopped"
}

function Show-Status {
    Assert-PgAvailable
    if (-not (Test-Path (Join-Path $PgData "PG_VERSION"))) {
        Write-Host "[db] not initialized (run scripts\dev_db.ps1 start)"
        return
    }
    & (Join-Path $PgBin "pg_ctl.exe") -D $PgData status
    if (Get-PgReady) { Write-Host "[db] accepting connections on 127.0.0.1:$Port" }
    else { Write-Host "[db] not ready on port $Port" }
}

switch ($Command) {
    "start"   { Start-Database }
    "stop"    { Stop-Database }
    "status"  { Show-Status }
    "restart" { Stop-Database; Start-Database }
    "init"    { Initialize-PgData }
    "psql" {
        Assert-PgAvailable
        & (Join-Path $PgBin "psql.exe") -h 127.0.0.1 -p $Port -U $PgUser -d $Database
    }
    "help"    { Show-Usage }
}
