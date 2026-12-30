# Deployment Guide

## Docker Compose (Recommended)
1. Copy `.env.example` to `.env` and set strong random secrets for `SESSION_SECRET_KEY` and `API_KEY_PEPPER`.
2. For Live Mode, set `OPERATING_MODE=live`, `APP_ENV=production`, `COOKIE_SECURE=true` (behind TLS), and `GEMINI_API_KEY=<your-key>`.
3. Run:
   ```bash
   docker compose up --build -d
   ```
4. Verify health:
   - `http://localhost:8000/health`
   - `http://localhost:8000/ready`
   - `http://localhost:3000`

## Production Checklist
- Use PostgreSQL (`postgresql+psycopg://...`) for row-level locking (`FOR UPDATE`) and concurrent atomic reservations.
- Use Redis (`redis://...`) with `RATE_LIMIT_FAIL_MODE=fail_closed` when running multiple backend workers.
- Terminate HTTPS at a reverse proxy (Nginx, Caddy, Cloud Run, or ALB) and set `COOKIE_SECURE=true`.
- Restrict `CORS_ORIGINS` to your production frontend origin.
