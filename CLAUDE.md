# Working on Artioq

FastAPI and PostgreSQL backend in `backend/app`, React console in `frontend/src`, one worker (`app.worker`). Start with `docs/PHASE_8_EXECUTION_TRACKER.md`, which holds the current state and next action.

## Rules

- Never place a call, buy a number, spend credit, deploy or push without the owner's explicit approval. The GitHub repository is public.
- Never print or commit secrets. They live in `%LOCALAPPDATA%\Artioq` and `.env`.
- Never use phone numbers or other content from the pilot dataset.
- A simulated confirmation must never authorise a courier write.
- Customer turns go through `recover_turn` or `process_turn`. Do not add recovery rules to the voice layer.
- Never repeat an uncertain call or courier write. Reconcile by reading. `TMS_RETRY_WRITES` stays off until the owner approves it.
- Never await while holding a database lock in an async route. It can stop the event loop.
- STOP goes to Dellivery once, through `courier_opt_out.py`.
- Take locks in this order: conversation, `voice_control`, job, `voice_calls`.
- Report local doubles, the simulator and live evidence separately.

## Checks

Use a new, empty local database for each run, never a hosted one.

```powershell
$env:ARTIOQ_POSTGRES_TESTS = "1"; $env:PYTHONPATH = "backend"; $env:DATABASE_URL = "<isolated local URL>"
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest backend/tests -q
npm --prefix frontend run build
```

Without `ARTIOQ_POSTGRES_TESTS=1`, most safety tests are skipped.
