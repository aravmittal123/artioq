# Phase 7 final report

24 December 2026. **Verdict: local engineering is complete. Phase 7 as a whole is PARTIAL, because no genuine call has been made.**

## Verdicts

| Area | Verdict | Basis |
| --- | --- | --- |
| Local engineering | PASS | 315 tests passed, none failed or skipped |
| Simulator | PASS | Existing tests unchanged and passing. It still cannot authorise a courier write |
| Sarvam contract | PASS against documentation | Not exercised with the account |
| Provider adapter | PASS locally | 36 tests with local responses |
| Security | PASS locally | Hosted scheduler token rotation is still open |
| Credit management | PASS locally | Real billing not observed |
| Hosted integration readiness | PARTIAL | Not deployed. The hosted site runs older code without voice |
| Genuine outbound calling | BLOCKED | Needs KYC, a number, credentials, credit and approval |
| End-to-end live recovery | BLOCKED | Also needs the live transcript format verified |
| Live multilingual calling | BLOCKED | No language tested on a real call |
| Competition bonus eligibility | BLOCKED | No genuine call exists as evidence. The bonus rules were not reviewed |

## Report

| # | Item | Result |
| ---: | --- | --- |
| 1 | Inherited Git state | `main` at `ed8650a`, 22 commits ahead of GitHub, one untracked file: `docs/CLAUDE_CODE_HANDOFF.md` |
| 2 | Final Git state | Branch `claude/project-thread-2bt2ae`, local only. `main` is unchanged and the untracked file was left alone |
| 3 | Phase 7 work inherited | Simulator, speech adapter, migration `0010`, provider research |
| 4 | Phase 7 work added | Sarvam adapter, live call lifecycle, eligibility, dispatch, reconciliation, credit reservation, mid-call tools, webhook, console page, tests, guides |
| 5 | Files changed | `git diff --stat ed8650a` lists them |
| 6 | Migrations | `0011_voice_live`, additive. Downgrade refuses if genuine calls exist |
| 7 | Sarvam capabilities documented | Outbound creation, attempt lookup, tool authentication, transcript variable, shared credits, individual KYC option |
| 8 | Not documented or unverified | Idempotency key, cancel, hang up, live call events, balance API, signed instant webhooks, transcript format |
| 9 | Account entitlement | Dashboard navigation seen in the owner's screenshots. API access and calling unverified |
| 10 | Minimum recharge | A minimum exists. The amount is not published |
| 11 | Promotional rental | ₹59 per 30 days. End date unknown |
| 12 | Renewal risk | ₹159 is reserved. If credit is short, Sarvam releases the number with no grace period |
| 13 | Conservative budget | 12 calls of 55 seconds within ₹200 including assumed 18% GST. [Options](VOICE_CREDIT_MANAGEMENT.md) |
| 14 | Adapter | Complete for documented capabilities |
| 15 | Secure tools | Complete locally. Spoken confirmation goes to a person by default |
| 16 | Webhook authentication | Provider does not sign these. Per-call token plus authenticated status read |
| 17 | Durable dispatch | Complete. An uncertain call is never redialled. Exactly-once calling is not claimed |
| 18 | Credit reservation | Transactional, in integer paise |
| 19 | Simulator regression | 5 existing tests passed, plus a new separation test |
| 20 | PostgreSQL regression | 315 passed. Inherited baseline 122 passed |
| 21 | Provider contract tests | 36 passed |
| 22 to 25 | Workflow, security, concurrency and multilingual tests | Passed within 81 tool tests and 74 lifecycle tests. Text turns only, no speech |
| 26 | Latency | Local tool turn median 39 ms. No speech, network or hosted measurement |
| 27 | Frontend build | Passed |
| 28 | Fresh migration | Passed |
| 29 | Upgrade migration | Passed with existing records preserved |
| 30 | Hosted revision | Exact commit not exposed. It reports Phase 5 and has no voice routes |
| 31 | Genuine outbound call | None |
| 32 | Independent courier verification from a call | None live |
| 33 | Provider usage evidence | None. No credit used |
| 34 | External blockers | KYC, number, credentials, API access, transcript format, deployment approval, token rotation |
| 35 | Owner actions | [Setup checklist](SARVAM_INTEGRATION.md#account-setup-checklist), token rotation, then approvals |
| 36 | Commits | `34d4acd`, `2e42436` and the commit adding this report |
| 37 | Phase 7 verdict | PARTIAL: local engineering complete, live verification blocked |
| 38 | Phase 8 readiness | Not started. Local code does not block it. Starting needs the owner's authorisation |
