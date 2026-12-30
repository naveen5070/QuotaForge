# QuotaForge Local Setup Script (Windows PowerShell)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "=== QuotaForge Local Setup ===" -ForegroundColor Cyan

# 1. Check prerequisites
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: Python 3.12+ is required and was not found on PATH." -ForegroundColor Red
    exit 1
}
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: Node.js 20+ and npm are required and were not found on PATH." -ForegroundColor Red
    exit 1
}

# 2. Ensure .env exists
if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (local demo defaults)." -ForegroundColor Yellow
}

# 3. Create backend virtual environment & install dependencies
$VenvDir = Join-Path $RepoRoot "backend\.venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating Python virtual environment at backend\.venv..."
    python -m venv $VenvDir
}
Write-Host "Installing backend dependencies into backend\.venv..."
& $VenvPython -m pip install --upgrade pip --quiet
& $VenvPython -m pip install -r (Join-Path $RepoRoot "backend\requirements.txt")

# 4. Run database migrations safely
Write-Host "Applying database migrations (alembic upgrade head)..."
Push-Location (Join-Path $RepoRoot "backend")
& $VenvPython -m alembic upgrade head
Pop-Location

# 5. Install frontend dependencies
Write-Host "Installing frontend dependencies..."
Push-Location (Join-Path $RepoRoot "frontend")
if (Test-Path "package-lock.json") {
    npm ci
} else {
    npm install
}
Pop-Location

Write-Host ""
Write-Host "Setup complete!" -ForegroundColor Green
Write-Host "Double-click Start-QuotaForge.bat or run .\scripts\start-local.ps1 to launch." -ForegroundColor Green
Write-Host "Manual commands:"
Write-Host "  Backend:  cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Write-Host "  Frontend: cd frontend; npm run dev -- --host 127.0.0.1 --port 3000"
