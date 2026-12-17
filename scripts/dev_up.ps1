[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "stop", "status", "restart", "logs", "open", "help")]
    [string]$Command = "start",
    [Parameter(Position = 1)]
    [string]$Target = "web"
)

# Native Windows development lifecycle for CI: PostgreSQL + migrations +
# FastAPI backend + Vite frontend. FilmSens is managed separately by
# scripts\filmsens_up.ps1 so it can stay an independent component.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$LogDir = Join-Path $Root "data\logs"
$RunDir = Join-Path $Root "data\run"
$BackendPidFile = Join-Path $RunDir "backend.pid"
$FrontendPidFile = Join-Path $RunDir "frontend.pid"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if ($env:API_PORT) { $ApiPort = [int]$env:API_PORT } else { $ApiPort = 8000 }
if ($env:FRONTEND_PORT) { $FrontendPort = [int]$env:FRONTEND_PORT } else { $FrontendPort = 5173 }
$HealthUrl = "http://127.0.0.1:$ApiPort/healthz"
$ApiDocsUrl = "http://127.0.0.1:$ApiPort/docs"
$WebUrl = "http://127.0.0.1:$FrontendPort/"

function Show-Usage {
    Write-Host "Usage: scripts\dev_up.ps1 {start|stop|status|restart|logs|open|help}"
    Write-Host "  start   DB + migrations + API(API_PORT=$ApiPort) + frontend(FRONTEND_PORT=$FrontendPort)"
    Write-Host "  stop    stop frontend, backend and the workspace PostgreSQL instance"
    Write-Host "  logs    print recent backend/frontend logs"
    Write-Host "  open    open frontend (or: open api)"
    Write-Host "Environment: API_PORT, FRONTEND_PORT, FFMPEG_PATH, FFPROBE_PATH."
}

function Get-HttpStatus([string]$Url) {
    try {
        $request = [System.Net.HttpWebRequest]::Create($Url)
        $request.Proxy = $null
        $request.Timeout = 3000
        $request.ReadWriteTimeout = 3000
        $request.AllowAutoRedirect = $false
        $response = $request.GetResponse()
        $code = [int]$response.StatusCode
        $response.Close()
        return $code
    } catch [System.Net.WebException] {
        if ($_.Exception.Response) {
            $code = [int]$_.Exception.Response.StatusCode
            $_.Exception.Response.Close()
            return $code
        }
        return 0
    } catch {
        return 0
    }
}

function Get-ManagedPid([string]$PidFile) {
    if (-not (Test-Path $PidFile)) { return $null }
    try { return [int]((Get-Content -LiteralPath $PidFile -TotalCount 1).Trim()) } catch { return $null }
}

function Test-PidOwned([string]$PidFile) {
    $processId = Get-ManagedPid $PidFile
    if (-not $processId) { return $false }
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $processId" -ErrorAction SilentlyContinue
    if (-not $proc -or -not $proc.CommandLine) { return $false }
    $normalizedCmd = $proc.CommandLine.Replace("/", "\").ToLowerInvariant()
    $normalizedRoot = $Root.Replace("/", "\").ToLowerInvariant()
    return ($normalizedCmd.Contains($normalizedRoot))
}

function Stop-Managed([string]$Name, [string]$PidFile) {
    $processId = Get-ManagedPid $PidFile
    if (-not $processId) {
        Write-Host "[$Name] not running"
        return
    }
    if (-not (Test-PidOwned $PidFile)) {
        Write-Host "[$Name] pid $processId is not owned by this workspace; removing stale pid file"
        Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
        return
    }
    try {
        # Windows venv python.exe is a launcher whose real interpreter is a
        # child process; taskkill /T terminates the whole owned process tree.
        & taskkill.exe /PID $processId /T /F *> $null
        if ($LASTEXITCODE -ne 0) {
            Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
        }
        Write-Host "[$Name] stopped (pid $processId)"
    } catch {
        Write-Warning "[$Name] failed to stop pid ${processId}: $($_.Exception.Message)"
    }
    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
}

function Assert-PortFree([string]$Name, [int]$Port) {
    $listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    if ($listeners.Count -gt 0) {
        $owners = ($listeners | Select-Object -ExpandProperty OwningProcess -Unique) -join ","
        throw "$Name port $Port is already in use by PID $owners; stop that process or set a different port."
    }
}

function Wait-Http([string]$Name, [string]$Url, [string]$PidFile, [int]$Seconds) {
    for ($i = 0; $i -lt $Seconds; $i++) {
        if ((Get-HttpStatus $Url) -eq 200) {
            Write-Host "[$Name] ready: $Url"
            return
        }
        $managedPid = Get-ManagedPid $PidFile
        if ($managedPid -and -not (Test-PidOwned $PidFile)) {
            throw "$Name exited before becoming ready (see $LogDir)."
        }
        Start-Sleep -Seconds 1
    }
    throw "$Name health check timed out: $Url (see $LogDir)."
}

function Resolve-Tool([string]$EnvName, [string]$CommandName) {
    $configured = [Environment]::GetEnvironmentVariable($EnvName)
    if ($configured) {
        if (-not (Test-Path -LiteralPath $configured -PathType Leaf)) {
            throw "$EnvName points to a missing file: $configured"
        }
        return (Resolve-Path -LiteralPath $configured).Path
    }
    $found = Get-Command $CommandName -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($found) { return $found.Source }
    throw "$CommandName not found in PATH. Install FFmpeg (winget install Gyan.FFmpeg) or set $EnvName."
}

function Start-Managed([string]$Name, [string]$PidFile, [string]$OutLog, [string]$ErrLog, [string]$FilePath, [string[]]$Arguments, [string]$WorkingDirectory) {
    if (Test-PidOwned $PidFile) {
        Write-Host "[$Name] already running (pid $(Get-ManagedPid $PidFile))"
        return
    }
    New-Item -ItemType Directory -Force -Path $LogDir, $RunDir | Out-Null
    $process = Start-Process -FilePath $FilePath -ArgumentList $Arguments -WorkingDirectory $WorkingDirectory `
        -RedirectStandardOutput $OutLog -RedirectStandardError $ErrLog -WindowStyle Hidden -PassThru
    Set-Content -LiteralPath $PidFile -Value $process.Id -Encoding ASCII
    Write-Host "[$Name] spawned pid $($process.Id) -> $OutLog"
}

function Initialize-ChildEnvironment {
    $ffmpeg = Resolve-Tool "FFMPEG_PATH" "ffmpeg"
    $ffprobe = Resolve-Tool "FFPROBE_PATH" "ffprobe"
    if ($env:PGUSER) { $pgUser = $env:PGUSER } else { $pgUser = $env:USERNAME }
    if ($env:PGPORT) { $pgPort = [int]$env:PGPORT } else { $pgPort = 5432 }
    $env:DATABASE_URL = "postgresql+psycopg://$pgUser@127.0.0.1:$pgPort/cinematic_intelligence"
    $env:TEST_DATABASE_URL = "postgresql+psycopg://$pgUser@127.0.0.1:$pgPort/cinematic_intelligence_test"
    $env:FFMPEG_PATH = $ffmpeg
    $env:FFPROBE_PATH = $ffprobe
    # The native Windows WeMM cache is complete: avoid slow HuggingFace HEAD
    # checks (and read-only cache probes) on every model load. Set explicitly to
    # 0 before launching when testing an online model download instead.
    $wemmRevision = "f569414674a7452f60352c2981ee68f7c548e7f8"
    $wemmSnapshot = Join-Path $env:USERPROFILE ".cache\huggingface\hub\models--tencent--WeMM-Video-2B\snapshots\$wemmRevision\config.json"
    if (-not $env:HF_HUB_OFFLINE -and (Test-Path -LiteralPath $wemmSnapshot -PathType Leaf)) {
        $env:HF_HUB_OFFLINE = "1"
        $env:TRANSFORMERS_OFFLINE = "1"
        # trust_remote_code caches compiled/copied modules here. Keep it in the
        # workspace so a sandboxed backend can write it (the user-home cache may be read-only).
        $env:HF_MODULES_CACHE = Join-Path $Root "data\hf-modules"
        New-Item -ItemType Directory -Force -Path $env:HF_MODULES_CACHE | Out-Null
        Write-Host "[env] FilmMind WeMM cache=local/offline"
    }
    # TorchCodec needs shared FFmpeg DLLs (the CLI path above may be a static build).
    # tools\ is Git-ignored; without it backend/FilmMind keeps working with its old paths.
    $sharedRoot = Join-Path $Root "tools\ffmpeg-shared"
    if (Test-Path -LiteralPath $sharedRoot) {
        $sharedDll = Get-ChildItem -LiteralPath $sharedRoot -Recurse -Filter "avcodec-*.dll" -ErrorAction SilentlyContinue |
            Where-Object { $_.Directory.Name -eq "bin" } | Select-Object -First 1
        if ($sharedDll) {
            $env:PATH = "$($sharedDll.DirectoryName);$env:PATH"
            Write-Host "[env] torchcodec ffmpeg shared=$($sharedDll.DirectoryName)"
        }
    }
    $env:DATA_DIR = (Join-Path $Root "data")
    $env:API_PORT = "$ApiPort"
    $env:FRONTEND_PORT = "$FrontendPort"
    Write-Host "[env] ffmpeg=$ffmpeg"
    Write-Host "[env] database=127.0.0.1:$pgPort user=$pgUser"
}

function Start-Stack {
    if (-not (Test-Path -LiteralPath $Python)) {
        throw "Missing .venv\Scripts\python.exe. See docs\INSTALL_WINDOWS.md to create the Python 3.12 environment."
    }
    Initialize-ChildEnvironment
    & (Join-Path $PSScriptRoot "dev_db.ps1") start

    Write-Host "[migrate] alembic upgrade head"
    Push-Location $Root
    try {
        & $Python -m alembic -q -c "backend\alembic.ini" upgrade head
        if ($LASTEXITCODE -ne 0) { throw "Alembic migration failed" }
    } finally {
        Pop-Location
    }

    if (-not (Test-PidOwned $BackendPidFile)) {
        Assert-PortFree "API" $ApiPort
        Start-Managed "backend" $BackendPidFile (Join-Path $LogDir "backend.out.log") (Join-Path $LogDir "backend.err.log") `
            $Python @("-m", "uvicorn", "--app-dir", (Join-Path $Root "backend"), "app.main:app", "--host", "127.0.0.1", "--port", "$ApiPort") $Root
    } else {
        Write-Host "[backend] already running (pid $(Get-ManagedPid $BackendPidFile))"
    }

    if (-not (Test-Path (Join-Path $Root "frontend\node_modules\vite\bin\vite.js"))) {
        $npm = Get-Command "npm.cmd" -ErrorAction SilentlyContinue
        if (-not $npm) { throw "frontend\node_modules missing and npm.cmd not found in PATH" }
        Write-Host "[frontend] node_modules missing, running npm install"
        Push-Location (Join-Path $Root "frontend")
        try {
            & $npm.Source install --no-audit --no-fund
            if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
        } finally {
            Pop-Location
        }
    }

    $node = (Get-Command "node.exe" -ErrorAction Stop | Select-Object -First 1).Source
    $viteJs = Join-Path $Root "frontend\node_modules\vite\bin\vite.js"
    if (-not (Test-PidOwned $FrontendPidFile)) {
        Assert-PortFree "frontend" $FrontendPort
        Start-Managed "frontend" $FrontendPidFile (Join-Path $LogDir "frontend.out.log") (Join-Path $LogDir "frontend.err.log") `
            $node @($viteJs, "--host", "127.0.0.1", "--strictPort") (Join-Path $Root "frontend")
    } else {
        Write-Host "[frontend] already running (pid $(Get-ManagedPid $FrontendPidFile))"
    }

    try {
        Wait-Http "backend" $HealthUrl $BackendPidFile 40
        Wait-Http "frontend" $WebUrl $FrontendPidFile 60
    } catch {
        Stop-Managed "frontend" $FrontendPidFile
        Stop-Managed "backend" $BackendPidFile
        throw
    }
    Write-Host ""
    Write-Host "CI started:"
    Write-Host "  frontend  $WebUrl"
    Write-Host "  API docs  $ApiDocsUrl"
    Write-Host "  logs      $LogDir\{backend,frontend}.{out,err}.log"
}

function Stop-Stack {
    Stop-Managed "frontend" $FrontendPidFile
    Stop-Managed "backend" $BackendPidFile
    & (Join-Path $PSScriptRoot "dev_db.ps1") stop
}

function Show-Status {
    foreach ($item in @(
        @{ Name = "backend"; Pid = $BackendPidFile; Url = $HealthUrl },
        @{ Name = "frontend"; Pid = $FrontendPidFile; Url = $WebUrl }
    )) {
        if (Test-PidOwned $item.Pid) {
            Write-Host "[$($item.Name)] running pid $(Get-ManagedPid $item.Pid) HTTP $(Get-HttpStatus $item.Url)"
        } else {
            Write-Host "[$($item.Name)] not running"
        }
    }
    & (Join-Path $PSScriptRoot "dev_db.ps1") status
}

function Show-Logs {
    foreach ($file in @("backend.err.log", "backend.out.log", "frontend.err.log", "frontend.out.log")) {
        $path = Join-Path $LogDir $file
        Write-Host "--- $file ---"
        if (Test-Path $path) { Get-Content -LiteralPath $path -Tail 40 } else { Write-Host "(missing)" }
    }
}

switch ($Command) {
    "start"   { Start-Stack }
    "stop"    { Stop-Stack }
    "status"  { Show-Status }
    "restart" { Stop-Stack; Start-Stack }
    "logs"    { Show-Logs }
    "open" {
        if ($Target -eq "api") { Start-Process $ApiDocsUrl } else { Start-Process $WebUrl }
    }
    "help"    { Show-Usage }
}
