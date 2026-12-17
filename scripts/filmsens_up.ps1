[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("setup", "start", "stop", "status", "restart", "logs", "help")]
    [string]$Command = "start"
)

# Native Windows lifecycle for the independent FilmSens component.
# It has its own virtualenv, config, process, log and port (default 8001).
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Component = Join-Path $Root "components\filmsens"
$LogDir = Join-Path $Root "data\logs"
$RunDir = Join-Path $Root "data\run"
$PidFile = Join-Path $RunDir "filmsens.pid"
$Python = Join-Path $Component ".venv\Scripts\python.exe"
if ($env:FILMSENS_PORT) { $FilmsensPort = [int]$env:FILMSENS_PORT } else { $FilmsensPort = 8001 }
if ($env:API_PORT) { $CiPort = [int]$env:API_PORT } else { $CiPort = 8000 }
if ($env:FILMSENS_CI_URL) { $CiUrl = $env:FILMSENS_CI_URL } else { $CiUrl = "http://127.0.0.1:$CiPort" }
if ($env:FILMSENS_CONFIG) { $Config = $env:FILMSENS_CONFIG } else { $Config = Join-Path $Root "data\filmsens\config.json" }
$HealthUrl = "http://127.0.0.1:$FilmsensPort/health"
$WebUrl = "http://127.0.0.1:$FilmsensPort/"

function Show-Usage {
    Write-Host "Usage: scripts\filmsens_up.ps1 {setup|start|stop|status|restart|logs|help}"
    Write-Host "  setup   create components\filmsens\.venv and install requirements.txt (needs uv)"
    Write-Host "  start   start FilmSens API/static UI on :$FilmsensPort (CI expected at $CiUrl)"
    Write-Host "  stop    stop only FilmSens; does not touch CI"
    Write-Host "Environment: FILMSENS_PORT(8001), FILMSENS_CI_URL, FILMSENS_CI_TOKEN, FILMSENS_CONFIG."
}

function Find-Uv {
    $candidates = @()
    if ($env:UV_BIN) { $candidates += $env:UV_BIN }
    $candidates += (Join-Path $Root "tools\uv\uv.exe")
    $cmd = Get-Command "uv.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd) { $candidates += $cmd.Source }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) { return $candidate }
    }
    return $null
}

function Get-HttpStatus([string]$Url) {
    try {
        $request = [System.Net.HttpWebRequest]::Create($Url)
        $request.Proxy = $null
        $request.Timeout = 3000
        $request.ReadWriteTimeout = 3000
        $response = $request.GetResponse()
        $code = [int]$response.StatusCode
        $response.Close()
        return $code
    } catch {
        return 0
    }
}

function Get-ManagedPid {
    if (-not (Test-Path $PidFile)) { return $null }
    try { return [int]((Get-Content -LiteralPath $PidFile -TotalCount 1).Trim()) } catch { return $null }
}

function Test-PidOwned {
    $processId = Get-ManagedPid
    if (-not $processId) { return $false }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue
    if (-not $proc -or -not $proc.CommandLine) { return $false }
    return ($proc.CommandLine.Replace("/", "\").ToLowerInvariant().Contains($Component.Replace("/", "\").ToLowerInvariant()))
}

function Install-FilmsensEnv {
    $uv = Find-Uv
    if (-not $uv) {
        throw "uv.exe not found. Put it at tools\uv\uv.exe, add it to PATH, or set UV_BIN."
    }
    $basePython = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path $basePython)) {
        throw "Create the CI .venv first (Python 3.12), or run uv venv components\filmsens\.venv --python 3.12."
    }
    # Keep the cache inside the workspace (also avoids cross-context lock issues).
    if (-not $env:UV_CACHE_DIR) { $env:UV_CACHE_DIR = Join-Path $Root "data\uv-cache" }
    if (-not $env:UV_LINK_MODE) { $env:UV_LINK_MODE = "copy" }
    & $uv venv (Join-Path $Component ".venv") --python $basePython
    if ($LASTEXITCODE -ne 0) { throw "uv venv failed" }
    & $uv pip install --python $Python -r (Join-Path $Component "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "FilmSens requirements install failed" }
    Write-Host "FilmSens environment ready: $Python"
    Write-Host "Whisper downloads its model on first transcription; OmniShotCut needs its checkpoint separately."
}

function Start-Filmsens {
    if (-not (Test-Path -LiteralPath $Python)) {
        throw "Missing $Python. Run: scripts\filmsens_up.ps1 setup"
    }
    New-Item -ItemType Directory -Force -Path $LogDir, $RunDir, (Split-Path $Config -Parent) | Out-Null
    if (-not (Test-Path $Config)) {
        Copy-Item -LiteralPath (Join-Path $Component "config.example.json") -Destination $Config
        Write-Host "[filmsens] generated config: $Config"
    }
    if (Test-PidOwned) {
        Write-Host "[filmsens] already running (pid $(Get-ManagedPid))"
        return
    }
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $FilmsensPort -ErrorAction SilentlyContinue)
    if ($listeners.Count -gt 0) {
        throw "FilmSens port $FilmsensPort is already in use."
    }
    # Make the local uv.exe available to FilmSens's OmniShotCut subprocess lookup.
    $localUvDir = Join-Path $Root "tools\uv"
    if (Test-Path (Join-Path $localUvDir "uv.exe")) {
        $env:PATH = "$localUvDir;$env:PATH"
    }
    if (-not $env:UV_CACHE_DIR) { $env:UV_CACHE_DIR = Join-Path $Root "data\uv-cache" }
    if (-not $env:UV_LINK_MODE) { $env:UV_LINK_MODE = "copy" }
    $env:FILMSENS_CONFIG = $Config
    $env:FILMSENS_CI_URL = $CiUrl
    if ($env:FILMSENS_PORT) { $env:FILMSENS_PORT = "$FilmsensPort" }
    $outLog = Join-Path $LogDir "filmsens.out.log"
    $errLog = Join-Path $LogDir "filmsens.err.log"
    $process = Start-Process -FilePath $Python -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$FilmsensPort") `
        -WorkingDirectory $Component -RedirectStandardOutput $outLog -RedirectStandardError $errLog -WindowStyle Hidden -PassThru
    Set-Content -LiteralPath $PidFile -Value $process.Id -Encoding ASCII
    for ($i = 0; $i -lt 40; $i++) {
        if ((Get-HttpStatus $HealthUrl) -eq 200) {
            Write-Host "[filmsens] ready: $WebUrl (pid $($process.Id), CI=$CiUrl)"
            return
        }
        if (-not (Test-PidOwned)) { throw "FilmSens exited before becoming ready; see $errLog" }
        Start-Sleep -Seconds 1
    }
    Stop-Filmsens
    throw "FilmSens health check timed out: $HealthUrl (see $LogDir)"
}

function Stop-Filmsens {
    $processId = Get-ManagedPid
    if (-not $processId) { Write-Host "[filmsens] not running"; return }
    if (-not (Test-PidOwned)) {
        Write-Host "[filmsens] stale pid file removed"
        Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
        return
    }
    & taskkill.exe /PID $processId /T /F *> $null
    if ($LASTEXITCODE -ne 0) {
        Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
    Write-Host "[filmsens] stopped (pid $processId)"
}

function Show-Status {
    if (Test-PidOwned) {
        Write-Host "[filmsens] running pid $(Get-ManagedPid) HTTP $(Get-HttpStatus $HealthUrl)"
    } else {
        Write-Host "[filmsens] not running"
    }
}

function Show-Logs {
    foreach ($file in @("filmsens.err.log", "filmsens.out.log")) {
        $path = Join-Path $LogDir $file
        Write-Host "--- $file ---"
        if (Test-Path $path) { Get-Content -LiteralPath $path -Tail 60 } else { Write-Host "(missing)" }
    }
}

switch ($Command) {
    "setup"   { Install-FilmsensEnv }
    "start"   { Start-Filmsens }
    "stop"    { Stop-Filmsens }
    "status"  { Show-Status }
    "restart" { Stop-Filmsens; Start-Filmsens }
    "logs"    { Show-Logs }
    "help"    { Show-Usage }
}
