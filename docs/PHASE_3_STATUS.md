# Phase 3 status

Phase 3 began from the verified Phase 2 handoff at `39e288e`.

The deterministic turn policy recognizes a limited set of direct opt-outs and explicit confirmations in English, Hindi, Hinglish, and Tamil. A confirmation requires the awaiting-confirmation state and the same revision the customer was shown. Ambiguous replies and replies containing additional instructions do not confirm an action. The policy never calls Dellivery.

The 12 policy cases passed in the default backend suite. The full run reported 36 passes and six PostgreSQL tests skipped because that run did not enable the PostgreSQL test mode.

## Persistent reattempt workflow

An authenticated operator can create a dated reattempt proposal for an NDR event belonging to their tenant. The customer receives a conversation credential stored as a hash with a 24-hour expiration. A customer turn can confirm only the pending proposal identified in the request and still current in PostgreSQL. The existing operator write endpoint consumes the confirmed proposal. Customer turns do not send a courier write directly.

STOP creates a durable shipment-scoped opt-out. Further proposals and operator dispatch checks reject that shipment. Shipment scope is intentional for this milestone because the current ingestion schema does not retain a shared customer identity across shipments. The turn audit stores the policy decision instead of the raw customer message.

The PostgreSQL-enabled backend suite passed **43 tests with zero failures and zero skips**. The new HTTP test covers proposal creation, refusal to execute a pending proposal, Hindi confirmation, persisted STOP, and rejection of subsequent proposals and dispatch. It does not send a live courier write.

## Local intent baseline and voice boundary

Customer turns now return a typed local interpretation for supported phrases. The rule set identifies English, Hindi, Hinglish, and Tamil signals, retains secondary and negated intents, and extracts unambiguous slots and pincodes. Interpretation does not change authorization. This is a limited fallback, and the measured accuracy does not support treating it as a complete multilingual agent.

The pilot benchmark read all 300 conversations and compared the final recognized intent to the gold action for supported labels. It matched 117 of 224 eligible cases (52.2%). English matched 26/77, Hindi 22/45, Hinglish 39/67, and Tamil 30/35. The remaining 76 conversations had labels outside this classifier. This metric does not measure completed recovery or external state. The benchmark prints aggregate counts only.

Speech recognition, synthesis, and telephony protocols plus a consent-gated session adapter define the voice boundary. Live calls and a real speech provider have not been integrated or verified.

The PostgreSQL-enabled backend suite passed 50 tests with zero failures and zero skips after the intent changes. Phase 3 remains partial. Open items include NVIDIA validation, broader intent coverage, customer chat UI and outreach, address and prepaid conversations, evaluator endpoints, an end-to-end recovery benchmark, and voice integration tests.
