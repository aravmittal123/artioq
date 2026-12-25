# Artioq

Artioq rescues failed cash-on-delivery parcels in India. It reads failed deliveries from Dellivery, talks to the customer in English, Hindi, Hinglish or Tamil, and turns the reply into one exact change: a new slot, a corrected address, prepaid payment or a return.

- Nothing is sent without a clear yes to the offer just shown.
- Artioq reads the courier's record before telling the customer a change is done.
- STOP ends contact and is passed to the courier.
- Operators see every case, take over when needed, and track rescues, time and cost.

**Status, 25 December 2026.** The hosted site runs Phase 8, and its evaluator passed 8 of 8 conversations on disposable sandbox shipments. Genuine outbound calling has never been used. See [the tracker](docs/PHASE_8_EXECUTION_TRACKER.md) and [test report](docs/PHASE_8_TEST_REPORT.md).

## Run it

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Set `DATABASE_URL` and `APP_SECRET_KEY` in `.env`. The console opens at `http://localhost:8080`.

There are no default users. For a local demo, set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`, then run:

```powershell
$env:PYTHONPATH = "backend"; python backend/scripts/bootstrap.py
```

## Test it

Use a new, empty local PostgreSQL database.

```powershell
$env:ARTIOQ_POSTGRES_TESTS = "1"; $env:PYTHONPATH = "backend"; $env:DATABASE_URL = "<local URL>"
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest backend/tests -q
npm --prefix frontend ci
npm --prefix frontend run build
```

## Evaluator API

| Step | Request |
| --- | --- |
| Start | `POST /api/eval/conversations` with `{"awb": "…", "tms_api_key": "…"}` |
| Each turn | `POST /api/eval/conversations/{id}/messages` with `{"text": "…"}` |

It needs `ENABLE_EVAL_API=true`. The [requirements matrix](docs/COMPETITION_REQUIREMENTS_MATRIX.md#evaluator-contract) shows the replies.

## Documentation

| Topic | Document |
| --- | --- |
| Problem, users and scope | [Discovery note](docs/discovery.md) |
| Design | [ARCHITECTURE.md](ARCHITECTURE.md) |
| Hosting, settings, deploy and rollback | [Production environment](docs/PRODUCTION_ENVIRONMENT.md) |
| Limits and cost | [Uptime and cost](docs/UPTIME_AND_COST_PLAN.md) |
| Courier API as observed | [api-contract.md](docs/api-contract.md) |
| Outbound calling | [Setup](docs/SARVAM_ACCOUNT_SETUP.md), [contract](docs/SARVAM_INTEGRATION.md), [security](docs/VOICE_SECURITY.md) |
| Use of AI | [AI_USAGE.md](docs/AI_USAGE.md) |
