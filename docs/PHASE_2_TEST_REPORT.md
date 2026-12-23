# Artioq Phase 2 engineering report

**Verdict: PARTIAL.** The read integration and a single disposable reschedule were verified. The worker now supports scheduled sync. Durable reattempt recovery was verified against PostgreSQL with simulated courier response loss. The full acceptance matrix remains open.

## Implementation

- HTTPX reuses connections and sends a bearer key bound to each gateway instance. The sandbox origin is fixed and redirects are disabled. Pydantic validates the consumed fields. The client bounds request time, attempts, and response size.
- PostgreSQL migration `0002_tms` adds quota scopes, expiring request reservations, and tenant checkpoints. A per-scope row lock serializes reservation decisions. Database time defines the rolling window. Bulk reads have a 25-request ceiling within the shared limit of 30. A 429 applies a shared cooldown.
- Ingestion maps `ndr_id` to tenant-scoped event identity and uses tenant plus AWB for shipments. It retains reason, attempt, timestamp, brand, and payment mode. A page transaction saves records, creates one deferred recovery job per new event, and advances the checkpoint. The worker does not dispatch deferred jobs.
- The reschedule gateway sends one POST with a caller-supplied idempotency key. A timeout or ambiguous response raises an explicit uncertain-write error. An independent shipment read can compare the date and slot. Matching state alone does not prove which operation caused the change.

```mermaid
flowchart LR
    A[Sync command] --> B[Reserve request in PostgreSQL]
    B --> C[Fetch and validate page]
    C --> D[Lock tenant checkpoint]
    D --> E[Insert shipment, event and deferred job]
    E --> F[Advance checkpoint in same transaction]
    C -->|Transient read failure| B
```

## Verification

| Check | Result |
|---|---|
| `python -m pytest backend/tests -q` with `PYTHONPATH=backend` | 5 passed, including simulated 500/429 and lost write response. |
| `npm --prefix frontend run build` | Passed. |
| `python -m alembic -c backend/alembic.ini upgrade head` | Passed on isolated PostgreSQL 16. |
| Pilot ZIP replay | 2,000 new events on the first pass and zero on replay. SQL counts confirmed exactly 2,000 events and 2,000 jobs. The two passes took 39.62 seconds locally. |
| Concurrent PostgreSQL quota | 35 attempts across eight threads. Exactly 30 reservations and five deferrals after fixing the empty-cooldown calculation. |
| Live gateway ingestion | Two successive batches of two pages each added 200 sandbox events total. |
| Disposable reschedule | A direct contract smoke test verified the real shipment changed from no slot to the requested morning slot. See [API contract](api-contract.md). The gateway's lost-response path was verified with HTTPX MockTransport. |

## Running local sync

Apply the migration, then configure `TMS_TENANT_ID` with the local Artioq tenant ID and `TMS_API_KEY` with that tenant's sandbox key. All processes sharing a key and PostgreSQL database must use the same application secret for quota fingerprints. Run `python backend/scripts/sync_tms.py` with `PYTHONPATH=backend` from the repository root. Each invocation processes at most ten pages and resumes from the saved checkpoint.

## Remaining acceptance work

The worker can run a sync batch at startup and at intervals configured through `TMS_SYNC_INTERVAL_SECONDS`. The default of zero disables it. Batches emit JSON log records with outcome and duration. Tenant members can inspect the checkpoint and last completed scan through `GET /api/v1/tenants/{tenant_id}/integrations/tms`.

Migration `0003_tms_writes` stores reattempt intent before dispatch. A repeated submission of the same operation ID returns the stored state. Read-only reconciliation records an observed match separately from a verified write response. An isolated PostgreSQL check simulated response loss, repeated the submission, reconciled the shipment, and asserted exactly one external dispatch.

Persist integration failure and health history and finish the requested metrics. Connect the durable write service to an authorized application workflow and verify it on a disposable sandbox shipment. Verify additional sandbox writes and implement supported action methods. Expand the PostgreSQL concurrency, rollback, lease, cooldown, and fault test matrix. Add tenant credential rotation and a dedicated security review before enabling hosted sync. Pagination can shift when the remote open list changes during a scan, so deduplication and later scans reduce duplicates and omissions without guaranteeing a consistent remote snapshot.
