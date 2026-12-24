# Phase 8 execution tracker

Updated 25 December 2026. Branch `claude/project-thread-pownbf`, not pushed or deployed. Results and evidence are in [the test report](PHASE_8_TEST_REPORT.md).

| Milestone | Status | Evidence and files | Blocker | Next action |
| --- | --- | --- | --- | --- |
| A. Repository audit | PASS | Started from `211c298`, 315 tests passing. `CLAUDE_CODE_HANDOFF.md` left as found. | None | None |
| B. Phase 7 local engineering | PASS | `voice_live.py`, `voice_tools.py`, `sarvam.py`, `test_voice_*.py` | None | None |
| C. Sarvam agent | PARTIAL | [Guide](SARVAM_ACCOUNT_SETUP.md), `artifacts/sarvam`, `test_sarvam_artifacts.py` | Owner's dashboard | Enter the settings by hand |
| D. Production settings | PASS, not applied | [Environment](PRODUCTION_ENVIRONMENT.md), `render.yaml`, `.env.example` | Approval | Apply with the deploy |
| E. Secrets | PARTIAL | No known secret in Git history, the built site or test output | `CRON_JOB_TOKEN` rotation not verified | Owner rotates it |
| F. Render and Neon | PARTIAL | Read-only checks. Upgrade from the hosted schema tested on a local copy. | Approval. Dashboards not opened. | Deploy |
| G. Backend, worker and console | PASS | `courier_opt_out.py`, `worker.py`, `recovery.py`, `operations.tsx` | None | None |
| H. Evaluator | PASS locally, BLOCKED hosted | `evaluator.py`, `test_evaluator.py`, `test_unseen_phrasing.py` | Disabled on the hosted site | Deploy |
| I. Security and privacy | PARTIAL | `web_security.py`, `test_web_security.py`, [voice security](VOICE_SECURITY.md) | Token rotation, hosted check | Check after deploy |
| J. Observability | PASS locally | Integration health, job runner status, timeline, JSON logs | None | Watch after deploy |
| K. Speed | PARTIAL | Local figures with sample sizes | Hosted figures need a deploy | Measure after deploy |
| L. Uptime and cost | PASS as a plan | [Plan](UPTIME_AND_COST_PLAN.md) | Actual use not seen | Owner checks the dashboards |
| M. Hosted acceptance | BLOCKED | None | Deploy, and approval for a sandbox write | Run the post-deploy checks |
| N. Genuine call | BLOCKED | None. No call has been placed. | KYC, API access, credentials, credit, separate approval | [Live plan](VOICE_LIVE_VERIFICATION.md) |
| O. Documents and submission | PASS as drafts | [Submission](SUBMISSION_READY.md), [walkthrough](WALKTHROUGH_PREPARATION.md), [matrix](COMPETITION_REQUIREMENTS_MATRIX.md) | Deploy, deadline conflict | Owner confirms the deadline |
| P. Final regression | PASS | 526 tests, console build, production image | None | CI after the push |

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

1. Deploy Phase 8.
2. Allow one disposable sandbox shipment and one evaluator conversation on the hosted site.
3. Turn on `TMS_RETRY_WRITES`, or leave it off.
4. Later, and separately: one call to the owner's own phone.
