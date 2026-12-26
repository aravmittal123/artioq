# Product overhaul report

Work of 25 and 26 December 2026, starting from revision `0f981db`. Local, simulated, live and blocked results are kept apart.

## What changed

- A public landing page, and a private guest workspace that needs no account
- A rebuilt console: command center, queue, shipment journey, conversations, voice, demo lab, analytics, evaluation lab, integration health and brand policies
- A design system with dark and light themes
- New read-only endpoints for metrics, activity, inbox, cases, system status and evidence
- A faster courier sync that stops cleanly when its time is up

The evaluator's paths, request and reply shapes, and synchronous writes are unchanged. **One reply changed:** a customer who asks for a person now gets a reply about that, in all four languages, instead of a general question.

## Implemented and tested locally

| Check | Result |
| --- | --- |
| Full suite on PostgreSQL 16 at `a29e631` | 570 passed, 0 failed, 0 skipped. 540 existed before. |
| New guest demo tests | 30: isolation, refused routes, limits, expiry, reset, all 10 scenarios in 4 languages, lost responses |
| Migration `0013` | Applied, removed and applied again |
| Production image | Built. Started with production settings and answered 12 probes as expected. |
| Type check, site build, `npm audit` | Passed, 0 vulnerabilities |
| Browser journeys | Demo lab in English, Hindi and Tamil, lost response, takeover and return, call simulator, policy change, export, command search, keyboard use of the queue. No console errors under the production content policy. |
| Widths | 1920, 1440, 1280, 1024, 768 and 390 px. No sideways scrolling in the final check. |
| Accessibility scan (axe) | 14 pages in both themes, no violations. A person using a screen reader has not tested it. |

### Page weight

| | Before | After |
| --- | ---: | ---: |
| JavaScript for the first page, compressed | 81.2 KB | 85.3 KB |
| Other pages | In the same file | Loaded on demand, each under 6 KB |
| Landing page, local, uncompressed with fonts | Not measured | 543 KB in 14 requests |

## Simulated

| Check | Result |
| --- | --- |
| Pilot replay at `a29e631` | 300 of 300 conversations, 152 of 152 annotated details |
| Writes | 209 verified, 0 repeated, 0 without a clear yes |
| Opt-outs | 15 of 15 passed on |
| Requests recognised | 224 of 224 with a supported label. 76 have none. |
| Speed | Median 57.7 ms and P95 106 ms for a whole turn on one computer |

The rules were developed with this sample in view, and its courier accepts every valid PIN code. The score does not predict results on hidden tests.

The guest demo's courier, first messages, reminders and calls are simulated.

### Replay with an unreliable courier

Run on 26 December at `2430c5e`. The simulated courier saved 20% of changes without answering, refused another 20% with a server error, and failed 10% of reads. A repeated idempotency key changed nothing, as Dellivery's documentation suggests.

| Measure | `TMS_RETRY_WRITES` off (today's setting) | On |
| --- | ---: | ---: |
| Expected outcome reached | 251 of 300 | 300 of 300 |
| Verified changes | 164 | 209 |
| Opt-outs passed on at once | 11 of 15 | 15 of 15 |
| Changes sent but answer lost | 44, all settled by reading | 63, all settled |
| Duplicate changes, or changes without a clear yes | 0 | 0 |

With the setting off, every miss is a change that the courier refused once. Artioq told the customer it was not verified and left it for a person. The setting resends the same request with the same key. How the real sandbox treats a repeated key has not been tested.

At the same revision, 585 automated tests passed and the replay with a reliable courier again reached 300 of 300, with 152 of 152 details.

### Cost for each rescue

| Channel | Cost for each rescued parcel | Basis |
| --- | --- | --- |
| Chat, in the pilot replay | ₹0 in model fees | 209 verified changes and no model request. Hosting is on free plans. |
| One-minute call | About ₹3.90 for each call, so ₹7.80 if every second call rescues a parcel | **Estimate.** Uses the call rates in `.env.example`. No call has been made, and the success rate is an assumption. |

The brief's target is under ₹10. SMS or WhatsApp fees would be added once a provider is connected.

## Deployed and observed live

Before this work, on 25 December, revision `e6bc6f5` passed 8 of 8 evaluator conversations on disposable sandbox shipments (median 6.46 s, P95 16.88 s). See [the Phase 8 report](PHASE_8_TEST_REPORT.md#hosted).

### This revision, `9d20b08`, on 26 December at about 8:30 to 8:50 AM IST

| Check | Result |
| --- | --- |
| Landing page, guest entry and all ten console pages | Worked. No browser errors. Guest entry took 6.2 s, and pages 3.6 to 7.5 s from a fresh load. |
| Guest journeys | English lost response, Hindi slot, Tamil address, takeover and return, call simulator, policy change |
| Health, status, evidence | 200. Status names no workspace. |
| API description, voice tool address, scheduler without a token | 404, 404, 401 |
| Evaluator with an empty body and with an invalid key | 422 and 401 |
| Courier sync | Healthy on the first visit after the deploy, which saved 3 pages. A full scan had finished earlier that morning. |
| **Evaluator with a real change** | **Not confirmed. The Dellivery sandbox answered every change tried with a 500, including requests sent to it without Artioq. Reads worked. Artioq told the customer that the change was not verified.** |

The last confirmed evaluator changes on a hosted site are therefore those at `e6bc6f5`.

### Conversation rules on the live site, 26 December, afternoon IST

Run as a guest at `9d20b08`, with the simulated courier.

| Case | Result |
| --- | --- |
| Landmark added | Offered, confirmed and verified. The word "opposite" was lost. Fixed in `2430c5e`, not yet deployed. |
| PIN that the courier does not serve, and an invalid PIN | No change sent. Artioq asked again. |
| Sunday slot in Hinglish | Refused, with the allowed days |
| Prepaid in Tamil | Confirmed, and the payment link was shown |
| Permanent refusal | Asked for confirmation, then returned to sender |
| Abuse | One polite reply, then a person takes over |
| Discount and refund | Refused |
| STOP in a Tamil chat | Contact ended. A later request changed nothing. |

The Dellivery sandbox was tried again that afternoon and still answered the creation of a test shipment with a 500.

## Implemented but not externally verified

- Evaluator changes at this revision, because the sandbox refused them
- Hindi and Tamil wording, which needs native speakers
- Sarvam voice

## Blocked

| Item | Needs |
| --- | --- |
| Genuine phone call | Sarvam setup, credit and the owner's separate approval |
| Render region and hosted speed | The owner's Render dashboard |
| Scheduler token rotation | The owner |
| Confirmed sandbox changes at this revision | Dellivery's sandbox accepting changes again |

## Problems found and fixed

| Problem | Fix |
| --- | --- |
| "Degraded, no completed scan" | See [the audit](PRODUCT_EXPERIENCE_AUDIT.md#a-fault-found-on-the-way) |
| Two messages saved in the same instant could swap places | Times never repeat within one process |
| A change still being checked was shown as waiting for the customer | Own state in the queue, inbox and shipment |
| Small font files were inlined and blocked by the content policy | Inlining turned off |
| A conversation stayed open after a late check proved the change | It is now resolved |

## Requirement matrix

"Live" is what had been seen on a hosted site at any revision.

| Requirement | Implementation | Where in the site | Test evidence | Live status | Limits |
| --- | --- | --- | --- | --- | --- |
| M1 Discovery | [discovery.md](discovery.md) | Linked from the README | Two pages | Public | None |
| M2 Courier client | `tms.py`, `tms_sync.py` | Integration health | `test_tms.py`, `test_tms_postgres.py` | Full scan and healthy sync seen. Changes seen on `e6bc6f5`. | Write retries off |
| M3 Recovery conversation | `recovery.py`, `recovery_policy.py`, `recovery_copy.py` | Demo lab, Conversations | `test_unseen_phrasing.py`, `test_guest_demo.py`, replay | 8 of 8 on `e6bc6f5` | Native review pending |
| M4 Writeback and timeline | `tms_writes.py`, `tms_reconciliation.py`, `insights.py` | Shipment details | `test_customer_chat_recovery.py`, lost-response test | Writes seen on `e6bc6f5` | None |
| M5 Console | `operations.py`, `insights.py`, `frontend/src/pages` | All console pages | Analytics test with known rows, browser checks | Seen as a guest | Final delivery not observed |
| M6 Privacy and safety | `web_security.py`, `courier_opt_out.py` | Demo lab, STOP | `test_web_security.py`, `test_evaluator.py` | STOP and refusals seen | None |
| G1 Evaluation harness | `benchmark_recovery.py`, `build_evidence.py` | Evaluation lab | 300 of 300, simulated | Not applicable | Known sample |
| G2 Brand configuration | `brand_policy.py` | Brand policies | `test_brand_policy.py` | Seen as a guest | None |
| Bonus: Hindi and Tamil script | `recovery_copy.py` | Demo lab | All scenarios in both | Seen on `e6bc6f5` | Native review pending |
| Bonus: PIN serviceability | `serviceability.py` | Demo lab, wrong address | `test_serviceability.py` | Seen for sample PINs | Postal list not loaded |
| Bonus: voice call | `voice_live.py`, `sarvam.py` | Voice recovery | 217 tests with a stand-in | **None** | Turned off |
