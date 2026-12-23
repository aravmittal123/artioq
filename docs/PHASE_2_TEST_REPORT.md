# Artioq Phase 2 engineering report

**Phase 2 competition readiness: PASS for the integration milestone. Extended engineering checklist: PARTIAL.** The official sandbox supports each pilot write outcome checked, and Artioq demonstrated its complete authorized reattempt path. Phase 3 can build the customer workflows, including calls to the verified address and prepaid operations. This verdict applies to Phase 2 integration and does not certify the whole competition submission.

## Final closure

### A. Mandatory competition requirements

| Phase 2 requirement | Result | Evidence |
|---|---|---|
| Authenticate and ingest Dellivery NDRs | PASS | Live sandbox worker fetched ten pages. PostgreSQL tests verify scheduled intervals, rollback, duplicate prevention, restart and graceful exit. |
| Preserve NDR reason and required identity fields | PASS | The five codes present in the official 2,000-event pilot pack are preserved verbatim. Focused tests cover unknown codes, missing optional payment mode and missing required fields. |
| Keep requests bounded under provider faults | PASS | Deterministic transport tests cover invalid credentials, 403, 429, 500, network timeout, malformed payloads and retry exhaustion. PostgreSQL verifies that 30 of 35 concurrent reservations are admitted, a shared cooldown survives across instances, and capacity recovers. |
| Verify pilot TMS write-back | PASS | The authorized application reattempt passed with independent live read-back. A direct sandbox address correction returned HTTP 200 and the subsequent GET matched all four fields. Direct prepaid verification returned a payment link and persisted `PREPAID_PENDING`. Address and prepaid remain provider contract evidence, with application customer workflows following in Phase 3. |
| Keep operation state safe after an interrupted write | PASS | PostgreSQL process tests prove that operation intent survives the dispatch boundary and that replay does not submit a second write. |
| Report integration health | PASS | Persisted success, failure and recovery tests verify unknown, healthy, degraded and healthy transitions. The tenant endpoint exposes the status without credentials or customer data. |

### B. Optional engineering improvements

Webhook delivery is optional in the pilot brief. Monitoring counters may lose unflushed samples on abrupt process exit. Shipment checkpoints and durable write intent have separate transaction boundaries. See [technical debt](TECHNICAL_DEBT.md).

### C. External verification limitations

Live 403 and 429 responses were not observed. Deterministic tests cover both paths. No live traffic was generated to force a 429. No external limitation blocks the Phase 3 handoff.

Final regression used isolated PostgreSQL with ARTIOQ_POSTGRES_TESTS=1. The full backend suite passed 30 tests with zero failures or skips and one dependency deprecation warning.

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

## Earlier verification and remediation history

## Historical remediation audit

### Scheduled worker and authorized sandbox write

The subprocess lifecycle test now verifies a first and second scheduled batch, graceful SIGTERM handler exit, and restart from the committed checkpoint against isolated PostgreSQL and a simulated courier. The test ages its own quota records before restart to model window expiration. The first run of this test hit the 25-request bulk ceiling, which prevented the expected third batch inside the test deadline. The corrected test preserves the shared quota policy.

Hard-exit subprocess tests terminate before the page transaction commits and at the simulated courier dispatch boundary after write intent commits. PostgreSQL preserved the old checkpoint and the uncertain write record. Resubmitting that operation did not call the simulated courier again. The crash test does not assert that the external shipment changed. A separate lost-response test covers read-only verification.

Live disposable sandbox checks observed HTTP 401, 404, and 422, a terminal page, prepaid pending and payment link creation, return to origin, opt-out, and identical same-key opt-out replay. Successful address write-back, webhook delivery, live 403, and live 429 headers remain open. See [the contract evidence](api-contract.md).

- A separate worker process automatically persisted ten real Dellivery pages and advanced its checkpoint to page 11. It recorded two HTTP 500 responses and two retries. This verifies automatic startup and pagination. It does not exercise a second scheduled interval or the new signal handlers.
- The authenticated application endpoint verified a confirmed reattempt on a newly created disposable sandbox shipment. Replaying the proposal returned the stored verified operation. An independent sandbox GET matched the date and slot stored in PostgreSQL. The initial smoke assertion incorrectly expected 11 total requests and observed 13 because of the two retries. The subsequent independent read-back passed.
- Migration `0004_tms_health` applied to isolated PostgreSQL. The tenant-authorized status endpoint reports cumulative request latency, requests, 429s, 500s, retries, duplicates, batch timestamps, uncertain writes and observed reconciliations. A write that has reserved its operation ID starts as uncertain, so this counter includes writes in flight. Request counters are flushed at batch or operation exit and can miss attempts if the process is killed before that flush.
- With `ARTIOQ_POSTGRES_TESTS=1`, `DATABASE_URL` pointing to isolated migrated PostgreSQL and `PYTHONPATH=backend`, `python -m pytest backend/tests -q` passed seven tests, with zero failures or skips and one dependency warning. New checks forced a database failure after page processing had begun, verified rollback and concurrent resume, and counted actual simulated write calls across simultaneous submissions and read-only reconciliation.
- Worker interval, restart, signal handling, and hard process exits are now covered by the PostgreSQL subprocess tests. The live worker evidence covers its first scheduled batch.

Local engineering is **PARTIAL**. Official Dellivery integration is **PARTIAL**. The pilot ZIP is present, and a fresh check returned HTTP 200 from both the official documentation and an authenticated NDR request.

| Requirement | Status | Source and evidence | Remaining limitation |
|---|---|---|---|
| Phase 1 prerequisites | PASS | Foundation regression tests passed | |
| Official contract | PARTIAL | `api-contract.md`, fresh documentation read | Other write and error responses |
| Sandbox authentication | PASS | Authenticated NDR returned 200 | |
| Async client | PARTIAL | `app/tms.py`, HTTPX mock tests passed | Malformed response and credential test matrix |
| Shared quota | PARTIAL | `app/tms_sync.py`, earlier PostgreSQL check admitted 30 of 35 | Restart and persisted cooldown coverage |
| Retry and jitter | PASS | `app/tms.py`, simulated 500 and 429 passed | |
| Pagination | PASS | `app/tms.py`, earlier four-page live ingestion | Failure scenarios tracked under fault testing |
| Normalization | PARTIAL | `app/tms.py`, 2,000 pilot records | Full malformed data coverage |
| Persistent ingestion | PASS | `app/tms_sync.py`, pilot SQL counts | |
| Deduplication | PASS | `app/tms_sync.py`, pilot replay plus PostgreSQL concurrency and rollback tests | |
| Checkpoints and restart | PASS | `app/tms_sync.py`, PostgreSQL rollback and hard-exit tests plus worker restart | |
| Scheduled worker | PASS | `app/worker.py`, PostgreSQL subprocess tests cover two intervals, shutdown, and restart | Live sandbox verification covers first batch |
| Authorized write and reconciliation | PARTIAL | `app/main.py` and `app/tms_writes.py`. PostgreSQL accepted a confirmed proposal and denied access across tenants. Earlier simulated response loss recorded one dispatch. | Endpoint-level live write, concurrent invocation, and crash tests |
| Migrations | PASS | `0003_tms_writes` previously applied on isolated PostgreSQL 16 | |
| Integration health | PARTIAL | `app/main.py` and `app/worker.py` expose progress and log batch results | Persistent failure and request metrics |
| Fault injection | PASS | PostgreSQL-enabled suite passed 13 tests, zero failures or skips, one dependency warning | Live errors are documented separately |
| Live sandbox | PARTIAL | Fresh authenticated read and prior disposable reschedule | Live authorized workflow and additional actions |
| Documentation and commits | PARTIAL | This audit and Git history | Final acceptance evidence pending |

The worker can run a sync batch at startup and at intervals configured through `TMS_SYNC_INTERVAL_SECONDS`. The default of zero disables it. Batches emit JSON log records with outcome and duration. Tenant members can inspect the checkpoint and last completed scan through `GET /api/v1/tenants/{tenant_id}/integrations/tms`.

Migration `0003_tms_writes` stores reattempt intent before dispatch. A repeated submission of the same operation ID returns the stored state. Read-only reconciliation records an observed match separately from a verified write response. An isolated PostgreSQL check simulated response loss, repeated the submission, reconciled the shipment, and asserted exactly one external dispatch.

Persist integration failure and health history and finish the requested metrics. Connect the durable write service to an authorized application workflow and verify it on a disposable sandbox shipment. Verify additional sandbox writes and implement supported action methods. Expand the PostgreSQL concurrency, rollback, lease, cooldown, and fault test matrix. Add tenant credential rotation and a dedicated security review before enabling hosted sync. Pagination can shift when the remote open list changes during a scan, so deduplication and later scans reduce duplicates and omissions without guaranteeing a consistent remote snapshot.
