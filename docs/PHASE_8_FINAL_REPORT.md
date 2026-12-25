# Phase 8 final report

25 December 2026. Local engineering is finished. Phase 8 is live, and no call has been placed.

## Verdicts

| Area | Verdict | Why |
| --- | --- | --- |
| Core application | PASS | Works end to end locally |
| Phase 7 local engineering | PASS | |
| Voice simulator | PASS | Local only, and cannot run in production |
| Sarvam integration | PARTIAL | Built and matched to the documentation. Never used with the account. |
| Genuine outbound calling | BLOCKED | No call placed |
| Genuine end-to-end voice recovery | BLOCKED | No call placed |
| Security | PARTIAL | Local checks pass. Scheduler token rotation is not verified. |
| Evaluation | PASS | Local replay only. The rules were developed with that sample in view. |
| Phase 8 deployment | PASS | `e6bc6f5` is live |
| Hosted acceptance | PARTIAL | 8 of 8 sandbox conversations pass. The console and a full sync were not seen, and replies are slow. |
| Competition submission readiness | PARTIAL | The live link works. The deadline, console and sync need the owner. |

## Report

| # | Item | Result |
| --- | --- | --- |
| 1 | Initial revision | `211c298` |
| 2 | Final revision | Tip of `claude/project-thread-pownbf`. See `git log`. |
| 3 | Inherited from Phase 7 | Sarvam adapter, call lifecycle, eligibility, credit reservation, tools, webhook, voice console, simulator |
| 4 | Added to Phase 7 | Agent text and tool files with a matching test, setup guide, opt-out from a call passed to Dellivery, neutral Hindi wording |
| 5 | Added in Phase 8 | Wider language and address understanding, courier opt-out, complete web chat, hosted ingestion, rescue metrics, web security, package upgrades, full CI, deployment and submission documents |
| 6 | Files changed | `git diff --stat 211c298` |
| 7 | Migrations | `0012_preferred_language`, one nullable column |
| 8 | Sarvam contract | PASS against documentation read on 24 and 25 December |
| 9 | Account configuration | Not verified: KYC, number status, API access, balance, renewal date, agent settings |
| 10 | Provider adapter | PASS locally |
| 11 | Secure tools | PASS locally. Hosted tools answer 404 while voice is off. |
| 12 | Webhook | PASS locally. Unsigned by Sarvam, so it only prompts an authenticated read. |
| 13 | Credit management | PASS locally. Real billing not seen. |
| 14 | PostgreSQL tests | 528 passed, 0 failed, 0 skipped |
| 15 | Frontend tests | There is no automated frontend suite. Main pages were checked in a browser. |
| 16 | Frontend build | PASS |
| 17 | Security tests | PASS: sign-in limits, headers, body size, tenant access, forged and replayed calls, secret scan, package audit |
| 18 | Concurrency tests | PASS: competing workers, simultaneous chat and voice confirmation, duplicate requests, two opt-out senders |
| 19 | Evaluator contract | PASS locally, and with the real sandbox. PASS on the hosted site. |
| 20 | Evaluation | 300 of 300 sample outcomes, 152 of 152 write details, 0 duplicate or unconfirmed writes |
| 21, 22 | Hosted backend and frontend | <https://artioq.onrender.com> |
| 23 | Hosted revision | Reports phase 8, `e6bc6f5`. GitHub `main` is `6ed1441`. |
| 24 | Worker health | PASS locally. The hosted plan has no worker and uses a scheduler. Its recent runs were not seen. |
| 25 | Migration revision | `0012`. The hosted app migrates before it starts and reports ready. The database was not opened directly. |
| 26 | Provider usage | Sarvam: none. NVIDIA: two synthetic requests, 280 tokens. |
| 27 | Genuine outbound call | None |
| 28 | Independent TMS verification | 8 of 8 new disposable sandbox shipments on 25 December, from this computer |
| 29 | Uptime limits | Sleeps after 15 idle minutes, about a minute to wake. [Plan](UPTIME_AND_COST_PLAN.md) |
| 30 | External blockers | Deploy approval, scheduler token, Sarvam account confirmation, native-speaker review, deadline conflict |
| 31 | Owner actions | [One checklist](OWNER_CHECKLIST.md) |
| 32 | Release commit | None yet |
| 33 | Submission | Needs the owner's remaining checks and approval |

Evidence, fixes and gaps are in [the test report](PHASE_8_TEST_REPORT.md).
