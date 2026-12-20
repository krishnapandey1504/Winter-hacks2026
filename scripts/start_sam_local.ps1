# BlanketRun — AWS SAM CLI Local Emulation Helper (No AWS Cloud Account Required)
# Requires: AWS SAM CLI installed AND Docker Desktop running.

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

if (-not (Get-Command sam -ErrorAction SilentlyContinue)) {
    Write-Host "AWS SAM CLI ('sam') was not found in PATH." -ForegroundColor Yellow
    Write-Host "Install it from https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-sam-cli.html"
    Write-Host "Meanwhile, you can run the exact same Lambda handlers locally with: .\scripts\start_local.ps1"
    exit 1
}

try {
    docker info --format '{{.ServerVersion}}' | Out-Null
}
catch {
    Write-Host "Docker daemon is not running. Start Docker Desktop first, then retry." -ForegroundColor Yellow
    exit 1
}

Set-Location $RepoRoot
python "$RepoRoot\scripts\init_db.py"

Write-Host "Building AWS SAM application..." -ForegroundColor Cyan
sam build

Write-Host "Starting SAM Local API Gateway on http://127.0.0.1:3000 ..." -ForegroundColor Cyan
Write-Host "In a second terminal, run:" -ForegroundColor Green
Write-Host "  cd frontend; `$env:VITE_API_BASE_URL='http://127.0.0.1:3000'; npm run dev"
sam local start-api --env-vars env.local.json --warm-containers EAGER
