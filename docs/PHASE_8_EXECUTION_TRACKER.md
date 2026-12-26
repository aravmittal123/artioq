# Phase 8 execution tracker

Updated 26 December 2026. Phase 8 results are in [the test report](PHASE_8_TEST_REPORT.md). The table below is the Phase 8 record from 25 December.

## Product overhaul

| Part | Status | Evidence | Next action |
| --- | --- | --- | --- |
| Audit | PASS | [Audit](PRODUCT_EXPERIENCE_AUDIT.md) | None |
| Guest access | PASS, live | [Demo security](DEMO_SECURITY.md), `test_guest_demo.py` | None |
| Landing page, console, demo lab | PASS, live | [Report](PRODUCT_OVERHAUL_REPORT.md), [screenshots](screenshots) | None |
| Sync speed | PASS, first live visit healthy | `tms_sync.py` | None |
| Evaluator changes on the hosted site | PASS | 25 of 25 outcomes on `443f2ab`. [Final acceptance](FINAL_ACCEPTANCE_REPORT.md) | None |
| Fixes from the final audit | WAITING, local commits | Street line, "before noon", busy courier, search label | Owner approves push and deploy, then repeat the address check live |
| Hosted speed | PARTIAL | About 15 s for a guest turn | Owner creates a [Singapore service](PRODUCTION_ENVIRONMENT.md#region) |
| Regression | PASS | 655 tests and the 300-conversation replay with a simulated courier, 26 December, after the last fix | None |
| Voice | BLOCKED | No call placed. Code live as `0ab91d3`, turned off. [Status](VOICE_LIVE_VERIFICATION.md). Owner reports agent version 2. | Commit the revised instructions, recharge, then ask for one call |

## Phase 8

| Milestone | Status | Evidence and files | Blocker | Next action |
| --- | --- | --- | --- | --- |
| A. Repository audit | PASS | Started from `211c298`, 315 tests passing. `CLAUDE_CODE_HANDOFF.md` left as found. | None | None |
| B. Phase 7 local engineering | PASS | `voice_live.py`, `voice_tools.py`, `sarvam.py`, `test_voice_*.py` | None | None |
| C. Sarvam agent | PARTIAL | [Guide](SARVAM_ACCOUNT_SETUP.md), `artifacts/sarvam`, `test_sarvam_artifacts.py` | Owner's dashboard | Enter the settings by hand |
| D. Production settings | PARTIAL | [Environment](PRODUCTION_ENVIRONMENT.md), `render.yaml`, `.env.example` | Saved values not seen | Owner checks Integration health |
| E. Secrets | PARTIAL | No known secret in Git history, the built site or test output | `CRON_JOB_TOKEN` rotation not verified | Owner rotates it |
| F. Render and Neon | PARTIAL | `e6bc6f5` is live and its database is ready | Automatic deploys did not run. Dashboards not opened. | Owner deploys `6ed1441` by hand |
| G. Backend, worker and console | PASS | `courier_opt_out.py`, `worker.py`, `recovery.py`, `operations.py` | None | None |
| H. Evaluator | PASS | `evaluator.py`, `backend/scripts/acceptance.py`: 8 of 8 on the hosted site and the real sandbox | None | None |
| I. Security and privacy | PARTIAL | `web_security.py`, `test_web_security.py`, [voice security](VOICE_SECURITY.md) | Token rotation not confirmed | Owner confirms |
| J. Observability | PASS locally | Integration health, job runner status, timeline, JSON logs | None | Watch after deploy |
| K. Speed | PARTIAL | Hosted median 6.46 s, P95 16.88 s, 27 requests | Database in Singapore, Render region unconfirmed | Compare the regions |
| L. Uptime and cost | PASS as a plan | [Plan](UPTIME_AND_COST_PLAN.md) | Actual use not seen | Owner checks the dashboards |
| M. Hosted acceptance | PARTIAL | [Hosted results](PHASE_8_TEST_REPORT.md#hosted) | Console and full sync not seen | Owner sends the Integration health page |
| N. Genuine call | BLOCKED | None. No call has been placed. | KYC, API access, credentials, credit, separate approval | [Live plan](VOICE_LIVE_VERIFICATION.md) |
| O. Documents and submission | PASS as drafts | [Submission](SUBMISSION_READY.md), [walkthrough](WALKTHROUGH_PREPARATION.md), [matrix](COMPETITION_REQUIREMENTS_MATRIX.md) | Deadline conflict | Owner confirms the deadline |
| P. Final regression | PASS | 528 tests, console build, production image, GitHub CI | None | None |

## Commands

```powershell
$env:ARTIOQ_POSTGRES_TESTS = "1"; $env:PYTHONPATH = "backend"; $env:DATABASE_URL = "<empty local URL>"
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest backend/tests -q
npm --prefix frontend run build
docker build -f Dockerfile.render -t artioq:local .
```

The owner's remaining steps are in [one checklist](OWNER_CHECKLIST.md). Verdicts are in [the final report](PHASE_8_FINAL_REPORT.md).

## Owner decisions

1. Phase 8 deploy: approved and done on 25 December.
2. Disposable sandbox shipments: approved on 25 December.
3. Turn on `TMS_RETRY_WRITES`, or leave it off.
4. Later, and separately: one call to the owner's own phone.
