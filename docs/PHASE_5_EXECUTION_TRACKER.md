# Phase 5 execution tracker

Baseline: Phase 4 commit `5a170b0`. The previous portal was a login screen plus placeholder workspaces. Phase 5 uses the existing FastAPI authentication, tenant memberships, recovery routes, and operation ledgers.

| Area | Implemented | Remaining |
|---|---|---|
| Shell and overview | Responsive workspace, login and logout, tenant selection, live totals, reason breakdown and verified courier trend. | Broader browser and accessibility coverage. |
| Queue | Server-side AWB search, reason and state filters, sorting and pagination. Conversation view filters on the server. | Date, brand, channel and owner filters. |
| Detail and timeline | Current NDR, proposal, operation status, persisted conversation history and tenant-scoped timeline. | Full history pagination and richer shipment context. |
| Operator workflow | Create and share a reattempt proposal, take over or release, post to web chat, and invoke the existing confirmed reattempt endpoint. STOP blocks operator posting. | Broader browser verification of release and verified write status. |
| Customer chat | Poll persisted history and operation results, send Unicode text, and confirm or opt out with quick replies. | Language selection and fully localized interface strings. |
| Health | Persisted TMS status and metrics, AI configuration and messaging channel. | Observed worker and AI provider health. |
| Verification | TypeScript and Vite, backend regression and a real browser against the built app with isolated PostgreSQL. | Full Phase 5 browser matrix and hosted acceptance. |

Build with `npm --prefix frontend run build`. For the browser smoke, install Playwright in the test environment, use a migrated isolated local PostgreSQL database, set `ARTIOQ_POSTGRES_TESTS=1` and `PYTHONPATH=backend`, then run `python backend/scripts/smoke_console.py`. Set `ARTIOQ_BROWSER_CHANNEL=msedge` for installed Edge, or install Playwright Chromium. The smoke uses synthetic records and a temporary loopback server. It does not call the courier or an external messaging provider.

## Follow-up verification

- Added date range in India time, brand, owner, and channel filters. Operator history now pages through 50 messages at a time.
- Customer chat has an English, Hindi, Hinglish, and Tamil selector for core controls and courier statuses. Stored conversation text remains in its original language.
- Migration `0009_console_health` stores observed job runner and AI clarification status. The UI reports stale and unobserved samples independently of configuration. This run did not generate a new live NVIDIA observation.
- The local Edge smoke passed takeover, release, keyboard takeover, older history, Tamil selection, and verified courier status rendering. The latter was a persisted test fixture, not a new live courier write. Build and PostgreSQL regression passed with 86 tests.
- Hosted deployment acceptance and a broader formal accessibility audit remain unverified.

## Hosted deployment and accessibility follow-up

- Render manually deployed `95287a1`. The public release reported Phase 5 and readiness returned HTTP 200. The deployed database reported migration `0009_console_health`.
- A temporary synthetic operator signed in against the public service and received HTTP 200 from overview, queue, capabilities, and TMS health. The fixture account and tenant were removed. The saved local administrator login was not accepted on the hosted service.
- An authenticated hosted scheduler call returned HTTP 200, and Neon recorded a fresh healthy job runner observation. Hosted NVIDIA clarification is disabled, so it has no live observation. Earlier local NVIDIA access evidence does not verify this deployment.
- The local Edge workflow passed keyboard focus on shipment opening, takeover and release, and 390-pixel layout. Axe found no WCAG A/AA violations in the tested login, overview, shipment details, customer chat, and mobile health states. This was not a manual screen-reader session.
