# Artioq architecture

React/Vite serves the operator shell. FastAPI exposes tenant-scoped APIs. PostgreSQL stores domain state and a durable job queue. A separate worker claims jobs with `FOR UPDATE SKIP LOCKED` and leases. Alembic owns schema changes. External providers are represented by protocols and are not active in Phase 1.

Every business row carries a tenant ID. Access to shipments and conversations is resolved through authenticated membership. Customer access uses a separate, expiring token hash. State transitions and version fields prevent stale conversation updates. The TMS operation ledger is reserved for Phase 4; no Phase 1 route executes TMS writes.

Phase 0 must establish the real Dellivery contract before Phase 2. The evaluation routes are reserved for Phase 3. Production deployment requires a real HTTPS host, secret injection, database backup, and monitoring.

## Outbound voice

Sarvam runs the telephone line, speech and dialogue. Artioq stays the authority for every recovery decision and courier update.

1. `voice_live.py` schedules a call, rechecks eligibility, reserves credit and saves intent in PostgreSQL before `sarvam.py` sends one creation request.
2. During the call, Sarvam's agent calls `voice_tools.py`. Each request is tied to one call, and turns go through `recover_turn`, which the evaluator also uses.
3. Confirmed changes use the existing proposal, operation ledger and independent Dellivery read.
4. The `voice_reconcile` job reads the provider's record to settle status, duration and cost. An uncertain call is never repeated.

`voice_calls.mode` separates `live` from `simulator`, and neither API can read or change the other's records. See [voice security](docs/VOICE_SECURITY.md).
