# Contributing to QuotaForge

Thank you for your interest in contributing to QuotaForge!

## Development Workflow

1. Fork the repository and create a feature branch from `main`.
2. Set up the local environment:
   - Backend: `cd backend && pip install -r requirements.txt`
   - Frontend: `cd frontend && npm install`
3. Make focused, well-tested changes. Never commit `.env` files, API keys, or personal data.
4. Run all checks before opening a pull request:
   - `cd backend && python -m pytest -v`
   - `cd frontend && npm test && npm run build`
5. Open a pull request describing the motivation, changes, and verification steps.
