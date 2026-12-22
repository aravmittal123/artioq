# Artioq Phase 1: judge walkthrough

## What Phase 1 proves

Artioq has a running local application foundation. Phase 1 does not claim a working Dellivery integration or an AI recovery agent. Those require the actual TMS contract and later phases.

## Request path

1. Nginx serves the built React/Vite frontend on port 8080 and proxies `/api` and `/health` to FastAPI. This gives the browser one origin and avoids cross-origin configuration in the deployed shape.
2. The login form POSTs email and password to `/api/v1/auth/login`. FastAPI verifies the Argon2 password hash and issues a signed, eight-hour JWT. It never returns the password hash.
3. Protected endpoints decode the JWT, load the active user, and check the user's tenant membership before querying shipments or conversations. Tenant ID is included in each business table to make ownership explicit.
4. SQLAlchemy maps domain objects to PostgreSQL. Alembic applies the initial schema migration. Unique constraints guard shipment AWBs, NDR event IDs, active episode conversations, and job idempotency keys.
5. The separate worker process claims due jobs from PostgreSQL using row locks and `SKIP LOCKED`, records a lease, and marks success or schedules a bounded retry. Jobs survive process restarts because the database is the source of truth.

## Why these choices

| Technology | Why used | Consequence in code |
|---|---|---|
| React, TypeScript, Vite | Fast, typed operator interface | `frontend/src/main.tsx` is the branded shell and sign-in flow. |
| Nginx | Serve static assets and proxy API | `frontend/nginx.conf` maps web requests to the API container. |
| FastAPI, Pydantic | Clear HTTP routes and validated request data | `backend/app/main.py` holds health, auth, and tenant routes. |
| PostgreSQL, SQLAlchemy, Alembic | Durable state, relational constraints, controlled migrations | Models are in `backend/app/models.py`; migration is in `backend/migrations`. |
| Argon2, JWT | Password verification and short-lived API sessions | `backend/app/security.py` hashes passwords and checks signed tokens. |
| Database worker | Durable scheduling without Redis/Celery | `backend/app/jobs.py` handles claims, leases, and retries. |
| Docker Compose | Repeatable local multi-process deployment | `docker-compose.yml` starts DB, API, worker, and web. |
| GitHub Actions | Repeatable checks per push | CI runs backend tests and the frontend production build. |

## Demonstration sequence

1. Show `docker compose ps`: all four services are running; API and database are healthy.
2. Open `http://localhost:8080`: the original Artioq logo and sign-in screen appear.
3. Sign in with a locally bootstrapped admin account. Explain that no default credential is shipped in Git.
4. Call `/health/live` and `/health/ready`: one checks process liveness; the other checks database connectivity.
5. Run `docker compose exec -T api python backend/scripts/smoke.py`: this verifies login, cross-tenant rejection, token tampering rejection, shipment read, worker execution, and no duplicate IDs from concurrent claims.
6. Restart API and worker. The completed job remains in PostgreSQL, demonstrating persistence.
7. Show the GitHub CI run and the public source repository.

## Honest limits

The dashboard is an empty-state shell. There are no real NDR metrics yet. TMS, LLM, voice, and automated outreach are intentionally disabled. Public HTTPS deployment, external uptime monitoring, and verified Dellivery action schemas require access to a host and the official pilot materials. A local smoke test does not prove production security or a real recovery outcome.
