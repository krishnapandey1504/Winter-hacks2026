# BlanketRun — Local Development Startup Script (No AWS Account Required)
# Starts:
#   1. Local Lambda Proxy Adapter (Python 3.11) on http://127.0.0.1:3001
#   2. Vite React dev server on http://localhost:5173

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

Write-Host "Initializing persistent SQLite database..." -ForegroundColor Cyan
python "$RepoRoot\scripts\init_db.py"

Write-Host "Starting BlanketRun Local API Gateway Proxy Adapter on http://127.0.0.1:3001 ..." -ForegroundColor Cyan
$env:BLANKETRUN_RUNTIME = "local-lambda-adapter"
$env:API_HOST = "127.0.0.1"
$env:API_PORT = "3001"
$env:CORS_ALLOW_ORIGIN = "*"
$apiProc = Start-Process -FilePath "python" -ArgumentList "`"$RepoRoot\backend\local_server.py`"" -WorkingDirectory $RepoRoot -PassThru -NoNewWindow

try {
    Start-Sleep -Seconds 1
    Write-Host "Starting React + Vite frontend on http://localhost:5173 ..." -ForegroundColor Cyan
    Set-Location "$RepoRoot\frontend"
    if (-not (Test-Path "node_modules")) {
        npm install
    }
    npm run dev
}
finally {
    if ($apiProc -and -not $apiProc.HasExited) {
        Write-Host "Stopping BlanketRun API server..." -ForegroundColor Yellow
        Stop-Process -Id $apiProc.Id -Force
    }
}
