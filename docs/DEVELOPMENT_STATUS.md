# Phase 2 engineering status

**Verdict: BLOCKED on the official Dellivery contract and pilot files.** Phase 1 regression verification passed. No live TMS transport, sync worker, normalized mapping, or external write was enabled.

| Prerequisite | Status | Evidence |
|---|---|---|
| Repository | PASS | Preflight began on clean `main` at `181b856`. |
| Backend startup, PostgreSQL schema and connectivity | PASS | Fresh isolated Compose project migrated the database and returned HTTP 200 from readiness. |
| Operator authentication and tenant authorization | PASS | Smoke test verified login, anonymous denial, cross-tenant rejection, and tampered token rejection. |
| Worker and PostgreSQL concurrent claims | PASS | Smoke test ran the heartbeat batch and verified that two concurrent claims processed exactly the two distinct due jobs. |
| State transitions | PASS | Existing invalid-transition regression passed. |
| Frontend and dependencies | PASS | Existing frontend dependencies built with `npm --prefix frontend run build`. Backend requirements built in Docker. |
| Security evidence | PARTIAL | Tenant authorization passed on synthetic data. TMS credentials, logging, and other external controls remain untested. |
| Contract and pilot data | BLOCKED | See [contract status](verified-tms-contract.md). |

The prior concurrent smoke assertion accepted one claimed job and raced the background worker. The revised smoke runs on a dedicated database without a background worker, explicitly executes a heartbeat through the batch and synchronizes two independent database sessions before claiming. CI runs the same PostgreSQL check. This verifies Phase 1 worker behavior and lays the groundwork for future ingestion tests.

## Commands and results

- `PYTHONPATH=backend python -m pytest backend/tests -q` → 3 passed, 0 failed, 0 skipped. One dependency deprecation warning.
- `npm --prefix frontend run build` → passed.
- `docker compose -p artioq-phase2-check up --build --wait api` → migrated, API healthy.
- `docker compose -p artioq-phase2-check exec -T api python backend/scripts/smoke.py` → both smoke checks passed.

There are no Phase 2 schema revisions, pilot performance measurements, external fault-injection results, or verified M2 or M4 results. The next modules are the TMS transport and shared request budget, followed by normalization, transactional ingestion and checkpointing. Their adapter and database constraints depend on the verified quota scope, event identity, ordering, and pagination behavior. Phase 3 should continue to treat shipment writes and reconciliation as unavailable until supported actions are documented and tested.
