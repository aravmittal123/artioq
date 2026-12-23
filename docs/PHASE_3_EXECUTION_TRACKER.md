# Phase 3 execution tracker

The working baseline was `48bb6cf`, which includes the requested `50e489b` milestone. Phase 3 remains partial.

| Milestone | Status | Implementation and verification | Remaining work |
|---|---|---|---|
| A. NVIDIA | Partial | `app/nvidia.py` bounds retries, handles quota, checks typed output, counts usage, and masks emails and long numbers in the synthetic-only path. The live probe returned matching typed English, Hindi, and Tamil intents. Hinglish matched through fallback. | Use a verified privacy boundary before sending any live customer input. |
| B. Intent and entities | Partial | `app/recovery_intent.py` resolves explicit relative days and ignores negated clauses for slot selection. Pilot intent benchmark remains 117/224, or 52.2%, with 76 out-of-label cases. | Context-aware interpretation and fresh held-out entity, negation, and coverage benchmarks. |
| C. Workflows | Partial | All five confirmed evaluator flows passed disposable live write-back. Reschedule corrections supersede stale offers. | Broader multi-turn collection and natural-language address, landmark, and refusal phrasing. |
| D. Responses | Partial | Localized reattempt clarification and confirmation templates for all four required language variants. | Extend to opening, verified outcome, uncertain writes, refusal, and reminder. |
| E. Evaluator | Verified for supported flows | `app/evaluator.py`, `app/evaluator_actions.py` and the TMS gateway implement confirmed reattempt, labeled address correction, landmark-only update, prepaid conversion and explicit permanent refusal. Independent sandbox reads verified all five. PostgreSQL tests assert that ambiguous replies and replay cause no extra writes. | Free-form address extraction and broader multilingual wording remain part of C and D. |
| F. Chat and outreach | Simulator verified | Chat restores persisted opening, turn summaries and simulated reminders. Worker tests verify one reminder for an eligible conversation. | Automatic first contact from newly ingested NDRs remains open. No real messages have been sent. |
| G. Fallback | Verified for supported workflows | Evaluator dispatch tests execute all five actions using local intent and confirmation without NVIDIA. | Free-form coverage remains under B and C. |
| H. Voice | Partial | Consent and final-turn gates feed the same authenticated PostgreSQL conversation flow. Test doubles verify a Hindi voice confirmation persists and matches chat state. | More speech cases, including Tamil normalization and pronunciation, remain. |
| I. Recovery benchmark | Executed, outcomes incomplete | The 300-case evaluator replay used PostgreSQL and a simulated courier, with no real writes. See the results in the status report. | Improve proposal coverage and obtain an interactive dataset or test harness with explicit customer confirmations. |
| J. Regression | Partial | PostgreSQL passed 59 tests, and the frontend production build passed with history and voice changes. | Rerun final acceptance after addressing the remaining behavior gaps. |

Resume with the remaining C workflows. Reuse the confirmed-action authorization and persistent operation records when adding verified courier writes. Local evaluator activation requires `ENABLE_EVAL_API=true`, migration `0005_eval_sessions`, and a persistent `EVAL_CREDENTIAL_KEY` generated with `Fernet.generate_key()`. Keep that application encryption key in a secret store. The evaluator supplies its own Dellivery key in the official start request.
