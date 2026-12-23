# Artioq Phase 4 engineering report

**Verdict: PASS for the fixed pilot scope.** The simulator is the reminder channel allowed by the brief. The live checks used disposable Dellivery shipments. Hosted rollout and production outreach are separate from this verification.

| Acceptance requirement | Evidence |
|---|---|
| Authorized write-back | The existing reattempt and generic ledgers share the tenant, shipment, ownership, revision, consent, opt-out, and conflict checks. The gateway repeats those checks after reserving quota and before sending a mutation. Typed address, prepaid, and refusal payloads reject unexpected fields. Tests changed ownership while a write was waiting and observed zero external writes on both paths. |
| Idempotency and durable state | Existing proposal and operation uniqueness constraints prevent duplicate dispatch. Migration `0007_write_integrity` enforces tenant ownership of generic operations and `0008_reconciliation_jobs` schedules existing uncertain records. A write reservation stages verification in its own PostgreSQL transaction before dispatch. |
| Lost responses and restart | The worker uses GET only with the original tenant's credential and shared request budget. Outage tests recovered both ledgers from a lost write response and failed reads. A subprocess terminated after the simulated courier accepted prepaid conversion and PostgreSQL preserved the pending verification job. The replacement verifier used one GET. An expired claim cannot overwrite its successor. |
| Timeline and reminders | Tenant-scoped shipment history records customer turns, simulated reminders, ownership changes, opt-outs and operation status. One reminder job per eligible conversation is enforced by a unique job key. Reply and takeover cancel pending reminders, and the worker checks eligibility under the conversation lock. Simulator records are labeled. |
| Takeover and STOP | Operator takeover and release invalidate stale confirmation. The dispatcher rejects human ownership and persistent shipment opt-out. STOP remains handled locally. The pilot matched 15/15 opt-outs with NVIDIA disabled. |
| PII and secrets | The existing NVIDIA advisory path sends fixed enums and booleans only. The worker decrypts evaluator credentials only for their bound conversation and never substitutes a development key. Timeline events omit credentials, addresses, and payment links. SQLAlchemy hides bound parameters. |
| Live courier | Independent sandbox reads verified reattempt, address, landmark, prepaid pending, and return to origin. Each disposable shipment was unchanged before confirmation. Replayed reattempt confirmation reused its existing operation. No payment was submitted. |
| Integrated regression | All 300 development pilot cases matched using the simulator, with 209 writes, zero duplicates, and all 152 comparable shipment details matched. No synthetic confirmation or model call was used in this replay. |

The PostgreSQL-enabled backend suite passed **86 tests, zero failures and zero skips**, with one dependency deprecation warning. Migration through `0008_reconciliation_jobs` and `docker compose config --quiet` passed.

To run automatic reconciliation, apply the migration and set `ENABLE_TMS_RECONCILIATION=true` on the process executing scheduled jobs. The evaluator credential encryption key must match the key used by the API. New reservations schedule their first read after one minute. The existing persistent job retry policy bounds attempts at three and uses backoff. Exhaustion records a shipment review event while leaving the underlying operation uncertain. It does not automatically resend the mutation.

An observed matching shipment state is distinct from a confirmed courier receipt. A write already on the wire cannot be retracted by takeover or STOP. The shared quota and confirmation guards apply to subsequent activity. No real customer outreach was sent.
