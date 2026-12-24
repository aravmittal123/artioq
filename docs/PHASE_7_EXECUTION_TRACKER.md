# Phase 7 outbound voice execution tracker

Updated 25 December 2026. Provider: Sarvam Voice Agents. Not pushed or deployed. The owner has since bought a number and authorised Phase 8, which is tracked in [its own document](PHASE_8_EXECUTION_TRACKER.md).

| Milestone | Status | Evidence and remaining work |
| --- | --- | --- |
| A. Repository and regression audit | COMPLETE AND VERIFIED | Inherited `ed8650a` on `main`, 22 commits ahead of GitHub, one untracked handoff note left as found. Baseline 122 passed. |
| B. Sarvam contract | COMPLETE AND VERIFIED against documentation | [Contract and gaps](SARVAM_INTEGRATION.md). Account entitlement is separate, see M. |
| C. Adapter and configuration | COMPLETE AND VERIFIED locally | `sarvam.py`, `config.py`, 36 contract tests. |
| D. Persistent live call lifecycle | COMPLETE AND VERIFIED locally | Migration `0011_voice_live`, `voice_live.py`. Ringing is not recorded because Sarvam documents no such event. |
| E. Eligibility and dispatch | COMPLETE AND VERIFIED locally | Checked at scheduling and again before dispatch. Uncertain calls are never redialled. |
| F. Mid-call recovery tools | IMPLEMENTED BUT UNVERIFIED live | `voice_tools.py`. Courier updates from speech are off by default until the real transcript format is seen. |
| G. Webhook processing | COMPLETE AND VERIFIED locally | Unsigned by the provider, so notifications only trigger an authenticated read. |
| H. Multilingual behaviour | PARTIAL | Text turns pass in four languages. Real speech and native review are open. |
| I. Credit management | COMPLETE AND VERIFIED locally | Integer paise, locked reservation, renewal reserve. Actual billing unverified. |
| J. Operations console | COMPLETE AND VERIFIED locally | `voice.tsx`, checked in Chromium at two widths. |
| K. Security and concurrency | COMPLETE AND VERIFIED locally | [Security](VOICE_SECURITY.md), [test report](PHASE_7_TEST_REPORT.md). |
| L. Hosted integration readiness | PARTIAL | See below. |
| M. Authorised live verification | EXTERNALLY BLOCKED | Needs confirmed KYC and API access, credentials, a deploy, credit and explicit approval. [Plan](VOICE_LIVE_VERIFICATION.md). |
| Agent setup files | COMPLETE AND VERIFIED against the code | [Guide](SARVAM_ACCOUNT_SETUP.md), `artifacts/sarvam`, `test_sarvam_artifacts.py`. Not yet entered in the dashboard. |
| N. Evidence and report | COMPLETE AND VERIFIED | [Test report](PHASE_7_TEST_REPORT.md). |

## Hosted state, read-only checks

`https://artioq.onrender.com` is healthy over HTTPS, redirects HTTP, refuses unauthenticated operations and scheduler requests, and has no voice routes. It therefore runs an older revision than this work. `/openapi.json` is public in production, although `/docs` is off. The evaluator is disabled there.

Before hosted voice: rotate `CRON_JOB_TOKEN`, deploy with approval, set the environment values in Render, and run jobs every minute during a test. `/api/v1/system/info` will then report the deployed revision.

## Exact next action

Follow [the Phase 8 tracker](PHASE_8_EXECUTION_TRACKER.md).

## Historical record before the Sarvam decision

| Area | Status | Evidence |
| --- | --- | --- |
| Provider decision | Blocked for live | Gnani Model APIs remain the speech candidate. Signed-in DotVoice KYC excludes personal accounts. Exotel is the next trial-verification candidate. No account has verified zero-cost live eligibility. |
| Call and event persistence | Implemented locally | Migration 0010, unique conversation attempt, event IDs, tenant-scoped API and durable jobs. |
| Eligibility | Implemented locally | Synthetic admin authorization, brand opt-in, recorded simulated reminder and outreach, response window, no inbound reply or opt-out, AI ownership and configurable IST hours. |
| Worker | Local simulator | Scheduler rechecks eligibility, defers outside the window, persists simulator acceptance and expires answered sessions. Provider dispatch, live credit reservation and uncertain-dispatch reconciliation remain dependent on the provider contract. |
| Consent, voice turns and writes | Implemented locally for transcript replay | Authenticated consent event required. Partial transcripts do not enter recovery. Full transcripts use the shared recovery service. Interruption clears the presented offer. Simulator confirmation is superseded in the same transaction and cannot authorize a courier action. |
| Webhooks, STT, TTS and turn-taking | Partial | Simulator event deduplication and ordered states. Existing consent-aware speech adapter and Tamil normalization are retained. Provider signatures, streaming, VAD, real speech and licensed voice selection are unverified. |
| Console | Partial | Tenant-scoped simulator status and timestamps appear in Integration health when enabled. Live outcomes and credit metrics are pending. |
| Live outbound bonus | Blocked | No authorized provider call, live voice turn, actual billing or voice-driven courier verification was recorded. |

### Simulator reproduction

Migrate an isolated database to Alembic head. In a non-production environment
set both `ENABLE_VOICE=true` and `ENABLE_VOICE_SIMULATOR=true`. An administrator
can enable `allow_voice` for a synthetic brand fixture. The simulator needs a
recorded synthetic outreach and reminder and waits for the configured response
window. The default simulation window is 10:00–18:00 IST. This is a simulator
setting and does not establish lawful calling hours.

The administrator can schedule via
`POST /api/v1/tenants/{tenant_id}/voice-simulator/calls` with a
`conversation_id` and `synthetic_only: true`. The standard Artioq worker
processes due jobs. Use
`POST /api/v1/tenants/{tenant_id}/voice-simulator/calls/{call_id}/events`
with a unique UUID `event_id` and an event `kind`. A normal fixture sequence
is `ringing`, `answered`, `consent`, `final` with transcript text, and
`completed`. No phone number is accepted. These are authenticated simulator
controls and do not represent a carrier webhook contract.

The simulator endpoint is unavailable in production and the worker will not
dispatch simulator jobs there. Each conversation can have one simulated attempt.
The simulator does not generate audio, charge credits or submit courier actions.

DotVoice is ineligible for the owner’s current account status. Verify whether Exotel accepts an individual student for its pre-KYC trial and whether it grants Voicebot and outbound API access without payment. No live provider code
is enabled. See [the India-only comparison](VOICE_PROVIDER_DECISION.md).

The upgraded Phase 6 database and a fresh local PostgreSQL database both reached Alembic head 0010. The production frontend build passed.

Fresh PostgreSQL regression passed 119 tests, with zero failures or skips. Evidence: artifacts/evaluation/phase7-local-regression.xml.

The simulator additionally verifies declining consent, busy termination, duration-limit completion and interruption invalidating the presented offer.

The current PostgreSQL regression passed 122 tests, zero failures or skips. Evidence: artifacts/evaluation/phase7-provider-selection.xml.

India-only reselection changed documentation only. The existing voice adapter and simulator rerun passed 7 tests with zero failures or skips. Evidence: artifacts/evaluation/phase7-india-provider-voice.xml.
