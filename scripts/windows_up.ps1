[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet("start", "stop", "status", "restart", "help")]
    [string]$Command = "start"
)

# Convenience entry point: CI stack (DB + API + frontend), then independent FilmSens.
$ErrorActionPreference = "Stop"
function Show-Usage {
    Write-Host "Usage: scripts\windows_up.ps1 {start|stop|status|restart|help}"
    Write-Host "  start   start PostgreSQL, CI API (:8000), CI frontend (:5173), FilmSens (:8001)"
    Write-Host "  stop    stop FilmSens, CI API/frontend and PostgreSQL"
    Write-Host "  status  show all component states"
}

function Start-All {
    & (Join-Path $PSScriptRoot "dev_up.ps1") start
    & (Join-Path $PSScriptRoot "filmsens_up.ps1") start
    Write-Host ""
    Write-Host "All local services:"
    Write-Host "  CI Web    http://127.0.0.1:5173/"
    Write-Host "  CI API    http://127.0.0.1:8000/docs"
    Write-Host "  FilmSens    http://127.0.0.1:8001/"
}

function Stop-All {
    & (Join-Path $PSScriptRoot "filmsens_up.ps1") stop
    & (Join-Path $PSScriptRoot "dev_up.ps1") stop
}

function Show-AllStatus {
    & (Join-Path $PSScriptRoot "dev_up.ps1") status
    & (Join-Path $PSScriptRoot "filmsens_up.ps1") status
}

switch ($Command) {
    "start"   { Start-All }
    "stop"    { Stop-All }
    "status"  { Show-AllStatus }
    "restart" { Stop-All; Start-All }
    "help"    { Show-Usage }
}
