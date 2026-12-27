# Competition requirements

Source: the owner's Round 2 blueprint and client pack, plus the [public page](https://acciojob.com/aiopen), read on 25 December 2026. "Ready" means it works in tests or in the guest demo. The live results are in [the final acceptance report](FINAL_ACCEPTANCE_REPORT.md).

**Deadline.** Sunday 27 December 2026, 11:59 PM IST, as stated on the competition page.

| Part | Points | Requirement | Status | Evidence |
| --- | ---: | --- | --- | --- |
| M1 | 10 | Discovery note, at most two pages | Done | [discovery.md](discovery.md) |
| M2 | 15 | Dellivery client: pages, 30 requests a minute, retries, no duplicates | Ready | `tms.py`, `tms_sync.py`, `test_tms.py`, `test_tms_postgres.py`. Reads retry with backoff. Write retries with the same key are built and tested, but off until the owner approves them. |
| M3 | 20 | Conversation by failure reason, four languages, structured outcome, confirmation, one reminder, refusal and abuse | Ready. Native review pending. | `recovery.py`, `recovery_language.py`, `test_unseen_phrasing.py` |
| M4 | 15 | Real courier updates and a timeline for each AWB | Verified on the hosted site on 26 December with 25 disposable sandbox shipments: every action in four languages. | [api-contract.md](api-contract.md), `test_customer_chat_recovery.py` |
| M5 | 15 | Live console with filters, detail, takeover, contacted, resolved, rescued % and time | Ready | `operations.py`, `insights.py`, `frontend/src/pages` |
| M6 | 10 | PII masking, STOP, no refund or discount | Ready | [VOICE_SECURITY.md](VOICE_SECURITY.md), `test_web_security.py` |
| Engineering | 15 | Deployed, exact evaluator contract, docs, tests | Deployed. The hosted evaluator reached 25 of 25 expected outcomes, with a median of 4.7 s for each request. | [FINAL_ACCEPTANCE_REPORT.md](FINAL_ACCEPTANCE_REPORT.md), [API.md](API.md) |
| G1 | | 300-conversation harness with accuracy and cost | Done locally. [Cost for each rescue](PRODUCT_OVERHAUL_REPORT.md#cost-for-each-rescue) | `backend/scripts/benchmark_recovery.py` |
| G2 | | Brand configuration | Done | `brand_policy.py` |
| Bonus | up to 30 | Native Hindi and Tamil script | Ready. Native review pending. | `recovery_copy.py` |
| Bonus | | Real PIN serviceability | Done | [PINCODE_SERVICEABILITY.md](PINCODE_SERVICEABILITY.md) |
| Bonus | | Genuine outbound call | Blocked. No call has been placed. | [SARVAM_ACCOUNT_SETUP.md](SARVAM_ACCOUNT_SETUP.md) |
| Extra | | Telegram test chat | Built and off. The rules seen so far do not mention Telegram, so no points are claimed. | [TELEGRAM_INTEGRATION.md](TELEGRAM_INTEGRATION.md) |

## Evaluator contract

| Step | Request | Reply |
| --- | --- | --- |
| Start | `POST /api/eval/conversations` with `{"awb": "…", "tms_api_key": "…"}` | `{"conversation_id": "…", "messages": [{"text": "…"}]}` |
| Each turn | `POST /api/eval/conversations/{id}/messages` with `{"text": "…"}` | `{"messages": [{"text": "…"}]}` |

The supplied key is used for that conversation's courier calls. It is encrypted at rest and never logged or returned. Artioq never substitutes its own key. Starting again for the same event and key returns the same conversation.

Each evaluation is kept in its own isolated workspace, so it does not appear in the owner's console.

## Other rules

| Rule | Status |
| --- | --- |
| Public repository created after the round opened | Created 22 December 2026. All phases are pushed. |
| Live link until 31 January 2027 | [Plan](UPTIME_AND_COST_PLAN.md) |
| AI use disclosed | [AI_USAGE.md](AI_USAGE.md) |
| 20 minute walkthrough, 50% of the round | [Preparation](WALKTHROUGH_PREPARATION.md) |
