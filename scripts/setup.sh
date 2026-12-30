#!/usr/bin/env bash
set -euo pipefail

echo "Setting up QuotaForge local environment..."

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

(cd backend && python3 -m pip install -r requirements.txt)
(cd frontend && npm install)

echo "Setup complete!"
echo "  Backend:  cd backend && uvicorn app.main:app --reload --port 8000"
echo "  Frontend: cd frontend && npm run dev"
