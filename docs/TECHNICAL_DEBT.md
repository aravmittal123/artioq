# Deferred Phase 2 improvements

- Webhooks. The Dellivery client brief requires timely outreach and TMS write-back without specifying webhook delivery. Scheduled ingestion already provides the Phase 2 synchronization path.
- Persist per-request health counters if operations later require exact accounting across abrupt exits. An exit before a batch flush can lose monitoring counts. Checkpoints and write intent are persisted independently.
- Verify live provider 403 and 429 semantics if a suitable permission scenario or a naturally occurring limit response becomes available. Deterministic tests cover the client paths.

## Deferred Phase 4 production improvements

- Keep the simulated reminder channel for the pilot. A production messaging integration needs a separately authorized provider and recipient policy.
- The worker reports state that matches a requested change separately from a verified write response. Stronger causality depends on a durable operation receipt from Dellivery. Do not automatically resend uncertain writes.
- Scope opt-out to the shipment identity currently available to Artioq. Cross-shipment suppression needs an authorized shared customer reference.
