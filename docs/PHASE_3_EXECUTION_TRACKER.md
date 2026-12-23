# Phase 3 execution tracker

The working baseline was `48bb6cf`, which includes the requested `50e489b` milestone. Phase 3 remains partial.

| Milestone | Status | Implementation and verification | Remaining work |
|---|---|---|---|
| A. NVIDIA | Partial | `app/nvidia.py` bounds retries, handles quota, checks typed output, counts usage, and masks emails and long numbers in the synthetic-only path. The live probe returned matching typed English, Hindi, and Tamil intents. Hinglish matched through fallback. | Use a verified privacy boundary before sending any live customer input. |
| B. Intent and entities | Partial | `app/recovery_intent.py` resolves explicit relative days and ignores negated clauses for slot selection. Pilot intent benchmark remains 117/224, or 52.2%, with 76 out-of-label cases. | Context-aware interpretation and fresh held-out entity, negation, and coverage benchmarks. |
| C. Workflows | Partial | `app/recovery.py` supersedes a pending proposal on an explicit reschedule correction and issues a replacement when date and slot are clear. PostgreSQL test verifies stale confirmation is ignored. | Address, landmark, refusal, prepaid, and broader multi-turn collection. |
| D. Responses | Partial | Localized reattempt clarification and confirmation templates for all four required language variants. | Extend to opening, verified outcome, uncertain writes, refusal, and reminder. |
| E. Evaluator | Verified for reattempt | `app/evaluator.py` and migration `0005_eval_sessions` implement the official endpoints with sealed evaluator credentials and separate conversation scopes. PostgreSQL contract tests verify cross-key isolation, confirmation and replay. Both HTTP endpoints completed a real disposable sandbox reattempt and an independent lookup matched the requested slot. | Address, prepaid and refusal are escalated and remain outside the implemented evaluator action set. |
| F. Chat and outreach | Partial | `frontend/src/recovery.tsx` displays replacements and removes stale offers while collecting details. Production build passed. | Persistent chat history, outreach simulator and reminders. |
| G. Fallback | Partial | Focused policy, adapter and intent suite passed 23 tests. | Cover complete workflows with provider disabled. |
| H. Voice | Pending integration | Existing consent adapter is preserved. | Connect the shared conversation handler and exercise speech test doubles. |
| I. Recovery benchmark | Pending | Intent-only pilot benchmark was rerun. | Replay the actual conversation engine with isolated TMS writes and measure outcomes. |
| J. Regression | Partial | PostgreSQL full suite passed 54 tests with zero failures or skips. Targeted workflow test and frontend build passed after a final collecting-state UI adjustment. | Rerun full acceptance after remaining workflows. |

Resume with the remaining C workflows. Reuse the confirmed-action authorization and persistent operation records when adding verified courier writes. Local evaluator activation requires `ENABLE_EVAL_API=true`, migration `0005_eval_sessions`, and a persistent `EVAL_CREDENTIAL_KEY` generated with `Fernet.generate_key()`. Keep that application encryption key in a secret store. The evaluator supplies its own Dellivery key in the official start request.
