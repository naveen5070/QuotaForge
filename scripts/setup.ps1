# QuotaForge Local Setup Script (Windows PowerShell)
$ErrorActionPreference = "Stop"

Write-Host "Setting up QuotaForge local environment..." -ForegroundColor Cyan

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example"
}

Write-Host "Installing backend dependencies..."
Push-Location backend
python -m pip install -r requirements.txt
Pop-Location

Write-Host "Installing frontend dependencies..."
Push-Location frontend
npm install
Pop-Location

Write-Host "Setup complete! Start backend and frontend:" -ForegroundColor Green
Write-Host "  Backend:  cd backend; uvicorn app.main:app --reload --port 8000"
Write-Host "  Frontend: cd frontend; npm run dev"
