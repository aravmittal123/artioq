# Phase 4 execution tracker

Baseline: Phase 3 commit `70e5c76`. The repository already provided two persistent ledgers, audited pilot confirmation, simulator reminders, and encrypted evaluator credentials. This pass preserves those tables and adds a shared reservation authorization gate. It does not claim a single transaction spanning PostgreSQL and Dellivery.

| Milestone | Status | Evidence and remaining work |
|---|---|---|
| A. Operation ledger and authorization | Partial | `app/write_authorization.py` joins tenant-owned proposal, conversation, NDR and shipment. It verifies current confirmation and locks the conversation before reservation. Migration `0007_write_integrity` adds tenant-scoped proposal foreign keys and a status check for generic operations. Full typed lifecycle and remaining dispatch eligibility checks are open. |
| B. Idempotent writeback and reconciliation | Partial | Both existing ledgers retain reserve-before-dispatch and read-only reconciliation. Uncertain operations deny new conflicting operations on the same shipment. Existing lost-response tests passed. Durable scheduled reconciliation and its coverage for all action types remain open. |
| C. Persistent shipment timeline | Partial | Dispatch reservation, verification, ownership changes and STOP produce durable, tenant-scoped events. The operator API exposes current events. Full timeline coverage and UI remain open. |
| D. Reminder automation | Partial | One durable simulator reminder per conversation, configurable 20-minute development default, cancellation on reply or takeover, and a worker check under the conversation lock. Real outreach delivery is unverified. |
| E. Human takeover | Implemented locally | Tenant operator takeover and release advance the revision, clear saved draft details, and invalidate pending proposals. Release does not bypass opt-out. PostgreSQL HTTP regression verified takeover, release and rejection of a stale confirmation. |
| F. STOP and opt-out | Partial | Existing multilingual detector remains in use. STOP is accepted during human ownership, takes the shipment reservation lock and records a timeline event. Opt-out scope remains shipment-based. |
| G. PII protection | Partial | SQLAlchemy hides bound parameter values. NVIDIA continues to receive only a fixed projection for production advisory calls. Expanded logging and storage audit remains open. |
| H. Concurrency and restart | Partial | Conversation row and shipment advisory locks serialize reservations. Existing hard-exit tests still pass. Dedicated race and restart tests spanning both ledgers remain open. |
| I. End-to-end verification | Partial | A live disposable reattempt was unchanged before confirmation, matched independent read-back afterward, and repeated confirmation left one reservation and one verified timeline event. The first probe stopped at an assertion; the subsequent probe passed. The local 300-case replay matched all outcomes and all 152 comparable details. Other live actions have Phase 3 evidence but were not rerun through the new reservation gate. |
| J. Final acceptance | Partial | Isolated PostgreSQL migrated through `0007_write_integrity`. Finish cross-action crash/reconciliation and safety coverage and rerun fixed acceptance. |

Resume with scheduled reconciliation on the existing worker and both ledgers. A reservation already committed before takeover or STOP is an uncertain external operation until independent evidence establishes its outcome. Do not retransmit automatically.
