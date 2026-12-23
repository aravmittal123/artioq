# Artioq

Artioq Smart Logistics is the foundation for a multilingual failed-delivery recovery system. Phase 1 contains the application shell, tenant-scoped API, persistence, and durable jobs. External TMS, AI, messaging, and voice actions are disabled.

## Local development

1. Copy `.env.example` to `.env` and set `DATABASE_URL` and `APP_SECRET_KEY`.
2. Start PostgreSQL locally, or run `docker compose up --build` when Docker is available. The containerized UI is at `http://localhost:8080`.
3. Backend: `pip install -r backend/requirements.txt`, `alembic -c backend/alembic.ini upgrade head`, then `uvicorn app.main:app --app-dir backend --reload`.
4. Frontend: `cd frontend`, `npm install`, `npm run dev`.
5. Checks: `PYTHONPATH=backend python -m pytest backend/tests`, `cd frontend && npm run build`, and `docker compose exec -T api python backend/scripts/smoke.py`.

The development bootstrap creates no default users or credentials. Set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD` only for a local demo, then run `PYTHONPATH=backend python backend/scripts/bootstrap.py` (PowerShell: `$env:PYTHONPATH='backend'; python backend/scripts/bootstrap.py`). Do not use demo credentials on a public deployment.

## Status

See [free hosting setup](docs/free-hosting.md) for the Render, Neon, and cron-job.org deployment.

See [Phase 2 status](docs/DEVELOPMENT_STATUS.md) for the PostgreSQL regression checks and the Dellivery contract blocker. Run the PostgreSQL smoke against a fresh, isolated Compose project with only the API and database running.

Phase 1 code is present. Production hosting, monitoring, external accounts, and Phase 0 TMS contract verification still require real infrastructure. See [ARCHITECTURE.md](ARCHITECTURE.md).
