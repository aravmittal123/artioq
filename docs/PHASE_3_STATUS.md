# Phase 3 status

Phase 3 began from the verified Phase 2 handoff at `39e288e`.

The deterministic turn policy recognizes a limited set of direct opt-outs and explicit confirmations in English, Hindi, Hinglish, and Tamil. A confirmation requires the awaiting-confirmation state and the same revision the customer was shown. Ambiguous replies and replies containing additional instructions do not confirm an action. The policy never calls Dellivery.

The 12 policy cases passed in the default backend suite. The full run reported 36 passes and six PostgreSQL tests skipped because that run did not enable the PostgreSQL test mode.

## Persistent reattempt workflow

An authenticated operator can create a dated reattempt proposal for an NDR event belonging to their tenant. The customer receives a conversation credential stored as a hash with a 24-hour expiration. A customer turn can confirm only the pending proposal identified in the request and still current in PostgreSQL. The existing operator write endpoint consumes the confirmed proposal. Customer turns do not send a courier write directly.

STOP creates a durable shipment-scoped opt-out. Further proposals and operator dispatch checks reject that shipment. Shipment scope is intentional for this milestone because the current ingestion schema does not retain a shared customer identity across shipments. The turn audit stores the policy decision instead of the raw customer message.

The PostgreSQL-enabled backend suite passed **43 tests with zero failures and zero skips**. The new HTTP test covers proposal creation, refusal to execute a pending proposal, Hindi confirmation, persisted STOP, and rejection of subsequent proposals and dispatch. It does not send a live courier write.

Phase 3 remains partial. General multilingual intent and entity extraction, customer chat UI and outreach, address and prepaid conversation flows, evaluator endpoints and benchmark, and voice remain open.
