# Phase 7 outbound voice execution tracker

| Area | Status | Evidence |
| --- | --- | --- |
| Provider decision | Blocked for live | Gnani Model APIs remain the speech candidate. DotVoice is first for India-only student trial verification, with Exotel as backup. No account has verified zero-cost live eligibility. |
| Call and event persistence | Implemented locally | Migration 0010, unique conversation attempt, event IDs, tenant-scoped API and durable jobs. |
| Eligibility | Implemented locally | Synthetic admin authorization, brand opt-in, recorded simulated reminder and outreach, response window, no inbound reply or opt-out, AI ownership and configurable IST hours. |
| Worker | Local simulator | Scheduler rechecks eligibility, defers outside the window, persists simulator acceptance and expires answered sessions. Provider dispatch, live credit reservation and uncertain-dispatch reconciliation remain dependent on the provider contract. |
| Consent, voice turns and writes | Implemented locally for transcript replay | Authenticated consent event required. Partial transcripts do not enter recovery. Full transcripts use the shared recovery service. Interruption clears the presented offer. Simulator confirmation is superseded in the same transaction and cannot authorize a courier action. |
| Webhooks, STT, TTS and turn-taking | Partial | Simulator event deduplication and ordered states. Existing consent-aware speech adapter and Tamil normalization are retained. Provider signatures, streaming, VAD, real speech and licensed voice selection are unverified. |
| Console | Partial | Tenant-scoped simulator status and timestamps appear in Integration health when enabled. Live outcomes and credit metrics are pending. |
| Live outbound bonus | Blocked | No authorized provider call, live voice turn, actual billing or voice-driven courier verification was recorded. |

## Local reproduction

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

DotVoice is the primary verification candidate. The next action is owner
signup through its optional-company, no-card public form and confirmation
of account entitlement, wallet terms, trial caller and exact call, media
and callback contracts. Exotel remains the backup. No live provider code
is enabled. See [the India-only comparison](VOICE_PROVIDER_DECISION.md).

The upgraded Phase 6 database and a fresh local PostgreSQL database both reached Alembic head 0010. The production frontend build passed.

Fresh PostgreSQL regression passed 119 tests, with zero failures or skips. Evidence: artifacts/evaluation/phase7-local-regression.xml.

The simulator additionally verifies declining consent, busy termination, duration-limit completion and interruption invalidating the presented offer.

The current PostgreSQL regression passed 122 tests, zero failures or skips. Evidence: artifacts/evaluation/phase7-provider-selection.xml.

India-only reselection changed documentation only. The existing voice adapter and simulator rerun passed 7 tests with zero failures or skips. Evidence: artifacts/evaluation/phase7-india-provider-voice.xml.
