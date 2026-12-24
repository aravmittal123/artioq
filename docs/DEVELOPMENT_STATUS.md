# Development status

Phase 7 local engineering is complete, and live calling is blocked on the owner's Sarvam account. See [the Phase 7 tracker](PHASE_7_EXECUTION_TRACKER.md). Phase 8 has not started. The Phase 2 record below is historical.

## Phase 2 engineering status

**Verdict: PARTIAL.** Local transport, request budget, checkpointed ingestion, and a disposable sandbox reschedule have verification evidence. See [the Phase 2 report](PHASE_2_TEST_REPORT.md) for remaining acceptance work.

| Prerequisite | Status | Evidence |
|---|---|---|
| Repository | PASS | Preflight began on clean `main` at `181b856`. |
| Backend startup, PostgreSQL schema and connectivity | PASS | Fresh isolated Compose project migrated the database and returned HTTP 200 from readiness. |
| Operator authentication and tenant authorization | PASS | Smoke test verified login, anonymous denial, cross-tenant rejection, and tampered token rejection. |
| Worker and PostgreSQL concurrent claims | PASS | Smoke test ran the heartbeat batch and verified that two concurrent claims processed exactly the two distinct due jobs. |
| State transitions | PASS | Existing invalid-transition regression passed. |
| Frontend and dependencies | PASS | Existing frontend dependencies built with `npm --prefix frontend run build`. Backend requirements built in Docker. |
| Security evidence | PARTIAL | Tenant authorization passed on synthetic data. TMS credentials, logging, and other external controls remain untested. |
| Contract and pilot data | PARTIAL | Pilot ZIP and authenticated sandbox reads verified on 23 Dec 2026. See [contract status](api-contract.md). Write and failure behavior remains untested. |

The prior concurrent smoke assertion accepted one claimed job and raced the background worker. The revised smoke runs on a dedicated database without a background worker, explicitly executes a heartbeat through the batch and synchronizes two independent database sessions before claiming. CI runs the same PostgreSQL check. This verifies Phase 1 worker behavior and lays the groundwork for future ingestion tests.

### Commands and results

- `PYTHONPATH=backend python -m pytest backend/tests -q` → 3 passed, 0 failed, 0 skipped. One dependency deprecation warning.
- `npm --prefix frontend run build` → passed.
- `docker compose -p artioq-phase2-check up --build --wait api` → migrated, API healthy.
- `docker compose -p artioq-phase2-check exec -T api python backend/scripts/smoke.py` → both smoke checks passed.
