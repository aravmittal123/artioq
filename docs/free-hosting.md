# Artioq free hosting

1. Create a Neon Free project. Use its direct PostgreSQL connection string with TLS and replace the URI scheme with `postgresql+psycopg://`. Put the result in Render's `DATABASE_URL` secret.
2. Import the GitHub repository as a Render Blueprint using `render.yaml`. Select the free web service. Supply a separate random scheduler token as `CRON_JOB_TOKEN`. Render generates the session signing secret. The container runs Alembic on startup and serves React and FastAPI from one HTTPS origin.
3. In cron-job.org, configure a GET monitor for `/health` every 10 minutes with failure alerts. It checks the API without using Neon. Use this cadence only if permitted for your Render workspace. Keep a single free web service in the workspace if budgeting for continuous operation.
4. Configure a POST for `/internal/run-jobs` every 30 minutes with the header `Authorization: Bearer <scheduler token>`. Enable failure alerts. Each call processes up to ten due jobs using the same queue as local Docker. Phase 1 only supports heartbeat jobs. Dellivery polling and reminders need their later implementations.
5. Verify the HTTPS homepage, `/health`, `/health/ready`, a seeded judge account, and an actual scheduled heartbeat. Check Render hours and Neon compute during January. A successful liveness check only confirms the API responds. Use readiness when checking database access.

Use separate credentials and synthetic demonstration data on the public service. Never commit connection strings or tokens.
