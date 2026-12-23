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

The PostgreSQL-enabled backend suite passed 50 tests with zero failures and zero skips after the intent changes.

## Customer reattempt page and NVIDIA probe

An operator-created proposal now returns a customer chat path. The bearer credential is in the URL fragment, and the page sends it in the authorization header when reading the current proposal or posting a reply. The page shows the proposed date and slot, acknowledges confirmation and opt-out, and distinguishes a saved confirmation from a completed courier update. It does not automatically send the link.

The configured NVIDIA chat endpoint was tested with four fixed synthetic turns. English, Hindi, and Tamil returned matching typed intents. Hinglish used the deterministic fallback and also matched. This four-example probe is not a benchmark. The provider adapter is used by the synthetic probe only. Live customer turns remain local. Four fault tests passed for valid output, malformed output, quota, and timeout.

The frontend production build and the 50-test PostgreSQL suite passed with the chat changes. The four additional provider tests passed separately. Phase 3 remains partial. Open items include broader intent coverage, automated outreach, address and prepaid conversations, evaluator endpoints, an end-to-end recovery benchmark, and voice integration tests.

The subsequent execution pass verified 54 PostgreSQL tests, added explicit relative-day reschedule corrections and stale-offer invalidation, and verified localized replacement prompts. The live synthetic probe matched three languages remotely and Hinglish through fallback. The pilot intent score remained 117/224.

## Evaluator endpoint delivery

Both official endpoints are implemented. The start route retrieves the shipment and its open NDR using the supplied evaluator key. A conversation lives in an isolated local tenant and stores the key encrypted with a separate application secret. The random conversation ID is the bearer capability for message requests because the official request has no additional authentication field. The message route uses the shared conversation engine and durable reattempt write service. It reports success only after shipment read-back and saves the resolved state.

Both endpoints were run on a disposable Dellivery shipment. A read before confirmation found no reattempt. After confirmation, an independent read matched the requested date and slot. The dedicated PostgreSQL test also verified isolated conversations for the same remote identifiers under two different keys, encrypted key persistence, request and response shape, feature flag, stale capability rejection and one write across duplicate confirmations. The full suite passed 55 tests, and the focused evaluator test passed again after adding the persisted resolved-state assertion. The evaluator currently escalates address, prepaid and refusal requests rather than writing them.

See the [execution tracker](PHASE_3_EXECUTION_TRACKER.md) for deployment configuration.

### Verified evaluator actions

The evaluator now accepts labeled address fields, preserves unspecified fields, validates serviceability and rejects an intervening address change. A landmark-only edit uses the same courier address contract. Prepaid conversion checks COD eligibility, returns a courier-issued HTTPS link when available, and does not claim payment completion. Permanent refusal requires an explicit refusal followed by a separate confirmation.

Disposable sandbox checks verified full address, landmark-only update, prepaid pending with a link, and return to sender. Independent reads showed no change before confirmation and the requested state afterward. The first prepaid attempt hit the provider quota and remained uncertain locally with COD unchanged remotely. A fresh disposable event passed after the quota window recovered. No ambiguous write was resent.

The full PostgreSQL run passed **59 tests, zero failures or skips**. The new HTTP/PostgreSQL tests count one outbound write for each confirmed action even when confirmation is replayed. Free-form address collection and broad multilingual phrasing are still outside this implementation.

### Chat history, reminders, and voice

The customer page restores its opening and saved turn summaries. A worker job can add one clearly labeled simulated reminder for an unanswered eligible conversation. It checks the conversation state, credential expiry, and shipment opt-out before recording a reminder. The test runs the worker twice and verifies only one entry. The voice adapter now feeds finalized, consented replies into the same authenticated conversation service. A speech double confirmed a proposal in Hindi and the chat snapshot showed the saved confirmation. The production frontend build passed and the PostgreSQL suite passed **59 tests with no failures or skips**.

### End-to-end pilot benchmark

The evaluator replayed 300 pilot conversations against a local PostgreSQL database and an isolated courier simulator. Literal replay produced 42 proposals and saw no explicit confirmation turns. It made no writes, observed 14 of 15 opt-outs, and left all 21 no-reply cases unchanged. The 55 redirection, closure, and no-promise labels do not currently have matching evaluator outcome handlers.

In a separate pass, a synthetic yes followed each open proposal. This resulted in 42 simulated writes matching the gold action category, 39 reattempts and three prepaid conversions, out of 209 cases with a gold write action. There were no duplicate writes or writes in a different gold action category. This comparison does not verify gold dates, slots, or address fields. The remaining 167 cases did not produce the expected write. No real shipments were changed. Pilot text stayed local and the run consumed no model tokens. The simulator's observed p95 original-turn latency was 47 ms on this machine.

Reproduce the literal pass with `python backend/scripts/benchmark_recovery.py <pilot-zip>` using an isolated migrated local PostgreSQL database, `ARTIOQ_POSTGRES_TESTS=1`, and `PYTHONPATH=backend`. The optional `--confirm-proposals` flag runs the synthetic-consent variant. Phase 3 remains partial because proposal coverage, broader multilingual and entity handling, and automatic first-contact initiation are unfinished.

### Multi-turn rescheduling and simulated first contact

Migration `0006_recovery_slots` persists a requested date or slot while the agent collects the other detail. It resolves relative dates at the time they are given and keeps the confirmation gate. The evaluator regression now sends the day and time in separate turns. Additional tests cover a constrained natural-language English address and explicit refusal in Hindi. These additions left the synthetic-consent pilot benchmark at 42/209 action matches.

With `ENABLE_OUTREACH_SIMULATOR=true`, the worker can consume deferred NDR recovery jobs and record the reason-specific opening as simulated first contact. It checks opt-out before creating a conversation. The PostgreSQL idempotency test verifies just one opening across repeated handling. It does not send messages externally.

### Multilingual address and refusal follow-up

The evaluator now accepts bounded address phrases and labeled fields across English, Hindi, Hinglish and Tamil, normalizes Unicode decimal digits, rejects duplicate field labels, and persists a collection marker for a follow-up address without a repeated command. Refusal patterns include explicit Hindi and Tamil variants. Negated cancellation, temporary unavailability, and wrong-recipient replies are tested to ensure they do not propose a write.

The synthetic-consent 300-case replay still matched **42/209** expected write actions, with no duplicate writes or writes of a different action category. The engine recorded 87 proposal or collection records and reached 42 open offers. None of the 55 address or 26 refusal pilot cases reached a verified write. Focused evaluator examples pass, but this remains a pilot-coverage gap. This pass used simulated TMS only.

Final PostgreSQL regression for this pass: 73 passed, zero failures or skips, one dependency warning.

### Detail-level acceptance and Tamil voice

The synthetic-consent replay now compares available gold details as well as action labels. Of 300 cases, 42/209 expected writes matched the action. All 39 verified reattempts matched the expected date and slot. The three prepaid cases had no comparable entity fields. No pilot address or refusal case reached write-back. The retry and confirmation rules still prevented duplicate writes.

Evaluator opt-out, uncertainty and clarification replies are localized in English, Hindi, Hinglish and Tamil. Benchmark opt-out detection reads the persisted conversation state, so wording changes do not affect its measurement. The shared voice adapter normalizes decimal digits and renders Tamil dates, times and pincodes for synthesis. A speech double verified a complete Tamil turn. The full PostgreSQL regression passed 74 tests with zero failures or skips and one dependency warning.

The live NVIDIA comparison returned valid matching intents on eight synthetic turns, compared with four matches for the local rules on the same examples. This small probe demonstrates feasibility and does not establish pilot accuracy. Live customer turns remain local because safe redaction of arbitrary addresses and names has not been verified. Phase 3 remains open on that boundary and pilot coverage.

### Pilot address and refusal repair

The evaluator recognizes more explicit multilingual refusal commands and confirmations. It parses address notices locally and keeps the usable parts of an address when the customer corrects an invalid pincode. The invalid value is never submitted. With `ENABLE_NVIDIA_CLARIFICATION=true`, multi-intent clarification can send fixed enums and booleans to NVIDIA. Names, addresses, pincodes, identifiers, and customer text are excluded. A suggestion can select only an already detected, non-negated intent for a clarification prompt. It cannot create a proposal or authorize a write. Transport tests verify the projection and disallow an invented action. The live advisory probe fell back after two requests.

The literal replay of all 300 pilot conversations recorded **200/209 matching write actions**, including **55/55 address**, **26/26 refusal**, **91/97 reattempt**, and **28/31 prepaid**. All **146** comparable address and reattempt detail sets matched. The other 54 matching writes had no reference details. No synthetic confirmations, duplicate writes, wrong action writes, or real courier writes occurred. The replay also observed 14/15 opt-outs and no writes for 21 no-reply cases. It does not grade the 55 unsupported nonwrite outcomes. This is a repeat run on the development pilot, not a held-out evaluation.

PostgreSQL regression: **76 passed, 0 failed, 0 skipped**, one dependency warning. Phase 3 acceptance is still partial. Phase 4 has not started.

### Shipment and opt-out closure

Hindi and Hinglish future delivery cues now disambiguate `kal` when accompanied by a time slot. Sending a UPI link is classified as prepaid, and Hinglish requests to stop sending messages persist opt-out. The literal 300-case replay matched **209/209 writes and 15/15 opt-outs**, with all **152/152** comparable write details matched. It made no duplicate writes and supplied no synthetic confirmations. No real shipments changed. PostgreSQL regression: **80 passed, 0 failed, 0 skipped**, one dependency warning. The 55 nonwrite cases and the accepted live NVIDIA hint remain open.

### Nonwrite outcomes and live advisory closure

The local policy records polite closure, delivery redirection, and refusal to promise a refund or discount as distinct auditable outcomes. Localized replies do not claim an external action. A conditional discount request invalidates a pending proposal. The full literal replay matched **300/300 expected outcome labels**: 209 writes, 15 opt-outs, 21 no-reply cases, 20 polite closures, 18 redirects, and 17 no-promise cases. There were no duplicate or unexpected simulated writes. All 152 comparable shipment details matched. This is the development pilot, not a held-out benchmark.

The live NVIDIA advisory probe accepted `address_update` after two requests, using only the fixed intent/language projection. No customer text or value was sent. The hint remains advisory and cannot create or confirm a shipment action. The full PostgreSQL regression passed **80 tests**, zero failures or skips, with one dependency warning.
