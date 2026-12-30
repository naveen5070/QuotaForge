# QuotaForge One-Click Local Launcher (Windows PowerShell)
param(
    [switch]$NoBrowser,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 3000
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

function Fail([string]$Message) {
    Write-Host ""
    Write-Host "ERROR: $Message" -ForegroundColor Red
    exit 1
}

Write-Host "=== Starting QuotaForge (Localhost Only) ===" -ForegroundColor Cyan

# 1. Prerequisites
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Fail "Python was not found on PATH. Install Python 3.12+ from https://www.python.org/downloads/."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Fail "Node.js/npm was not found on PATH. Install Node.js 20+ from https://nodejs.org/."
}

# 2. Ensure .env exists (copy safe demo template if missing)
if (-not (Test-Path ".env")) {
    if (-not (Test-Path ".env.example")) {
        Fail "Neither .env nor .env.example exists in $RepoRoot."
    }
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example." -ForegroundColor Yellow
}

# 3. Ensure backend venv and packages
$VenvDir = Join-Path $RepoRoot "backend\.venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "Creating Python virtual environment at backend\.venv..."
    python -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { Fail "Failed to create Python virtual environment." }
}

& $VenvPython -c "import fastapi, sqlalchemy, alembic, uvicorn, cryptography" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing missing backend dependencies..."
    & $VenvPython -m pip install -r (Join-Path $RepoRoot "backend\requirements.txt")
    if ($LASTEXITCODE -ne 0) { Fail "Backend dependency installation failed." }
}

# 4. Ensure frontend node_modules
$FrontendDir = Join-Path $RepoRoot "frontend"
if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "Installing frontend dependencies..."
    Push-Location $FrontendDir
    if (Test-Path "package-lock.json") { npm ci } else { npm install }
    $npmExit = $LASTEXITCODE
    Pop-Location
    if ($npmExit -ne 0) { Fail "Frontend dependency installation failed." }
}

# 5. Safely back up SQLite DB if present, then run Alembic migrations
$BackendDir = Join-Path $RepoRoot "backend"
$DbFile = Join-Path $BackendDir "quotaforge_demo.db"
if (Test-Path $DbFile) {
    $Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $BackupPath = Join-Path $BackendDir "quotaforge_demo.db.pre-migrate-$Stamp.bak"
    Copy-Item $DbFile $BackupPath -Force -ErrorAction SilentlyContinue
}

Write-Host "Checking and applying database migrations..."
Push-Location $BackendDir
& $VenvPython -m alembic upgrade head
$migExit = $LASTEXITCODE
Pop-Location
if ($migExit -ne 0) {
    Fail "Database migration failed. Check DATABASE_URL in .env or restore the backup in backend\."
}

# 6. Port checks
foreach ($Port in @($BackendPort, $FrontendPort)) {
    $inUse = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    if ($inUse) {
        Write-Host "Notice: Port $Port is already listening (PID $($inUse[0].OwningProcess)). Reusing existing listener if healthy." -ForegroundColor Yellow
    }
}

# 7. Start backend if not listening
$backendListening = Get-NetTCPConnection -State Listen -LocalPort $BackendPort -ErrorAction SilentlyContinue
if (-not $backendListening) {
    Write-Host "Starting QuotaForge backend on http://127.0.0.1:$BackendPort ..."
    Start-Process -FilePath $VenvPython `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$BackendPort" `
        -WorkingDirectory $BackendDir `
        -WindowStyle Minimized | Out-Null
}

# 8. Start frontend if not listening
$frontendListening = Get-NetTCPConnection -State Listen -LocalPort $FrontendPort -ErrorAction SilentlyContinue
if (-not $frontendListening) {
    Write-Host "Starting QuotaForge frontend on http://localhost:$FrontendPort ..."
    $env:VITE_API_PROXY = "http://127.0.0.1:$BackendPort"
    Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c", "set VITE_API_PROXY=http://127.0.0.1:$BackendPort && npx vite --host 127.0.0.1 --port $FrontendPort" `
        -WorkingDirectory $FrontendDir `
        -WindowStyle Minimized | Out-Null
}

# 9. Wait for readiness
$Ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$BackendPort/ready" -TimeoutSec 2
        if ($resp.status -eq "ready") { $Ready = $true; break }
    } catch {
        Start-Sleep -Seconds 1
    }
}
if (-not $Ready) {
    Fail "Backend did not become ready at http://127.0.0.1:$BackendPort/ready within 30 seconds."
}

$UiReady = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:$FrontendPort/" -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { $UiReady = $true; break }
    } catch {
        Start-Sleep -Seconds 1
    }
}
if (-not $UiReady) {
    Fail "Frontend did not respond on http://127.0.0.1:$FrontendPort within 30 seconds."
}

$Url = "http://localhost:$FrontendPort"
Write-Host ""
Write-Host "QuotaForge is ready!" -ForegroundColor Green
Write-Host "  App:     $Url"
Write-Host "  API:     http://127.0.0.1:$BackendPort"
Write-Host "  API Doc: http://127.0.0.1:$BackendPort/docs"
Write-Host "  Status:  Bound strictly to localhost (not exposed externally)." -ForegroundColor Cyan

if (-not $NoBrowser) {
    Start-Process $Url
}
