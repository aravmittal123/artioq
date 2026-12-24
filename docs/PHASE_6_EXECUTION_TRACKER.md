# Phase 6 execution tracker

| Milestone | Status | Evidence and remaining work |
| --- | --- | --- |
| A. Repository and data audit | Verified for provided fields | Parsed all 300 conversations and all 2,000 NDR events. The loader validates event timestamps, language and gold detail types. The pilot has no conversation-to-shipment key or per-turn labels. |
| B. Evaluation infrastructure | Verified for tested modes | Resumed 20 saved cases to 300 distinct results. Hard-exit probe recovered the committed row. Changed configurations are rejected. |
| C. Baseline | Verified | Inherited intent and recovery benchmarks were rerun. The frozen fallback baseline is documented. |
| D. Accuracy | Verified on executed fixtures | 300/300 strict pilot matches and 9/9 synthetic entity cases after fixing native PIN digits. Official per-turn entity accuracy remains unavailable. |
| E. Safety | Partial | 107 PostgreSQL tests passed. The documented matrix covers injection, sensitive-data canaries, exact STOP cases and takeover during inference. Full external and operator-race coverage is outside the executed evidence. |
| F. Latency and cost | Partial | Live evaluator advisory accepted one synthetic turn in 1,421 ms with 111 input and 28 output tokens. Billed cost and full-pilot benefit remain unverified. |
| G. Brand configuration | Verified for implemented controls | Tenant-scoped, version-checked admin update, language and tone preferences, action restrictions before proposal and dispatch. PostgreSQL checks included cross-tenant and stale version cases. |
| H. Native Hindi and Tamil | Partial | Localized evaluator failure, prepaid, takeover and advisory replies and voice STOP. Hindi and Tamil language-switch tests pass. An AI-assisted review covered all seven worksheet workflows and corrected wording. Independent human bilingual sign-off remains pending. See MULTILINGUAL_QUALITY.md for findings. |
| I. PIN code serviceability | Verified for sampled live contract and dispatch gates | India Post records checked independently. Live Dellivery serviceable and unserviceable responses observed. PostgreSQL verified zero writes after late ineligibility or unavailable lookup. No national postal directory is connected at runtime. |
| J. Final acceptance | Partial | Fallback and hybrid-enabled full pilot replays completed. A live NVIDIA advisory passed. Human bilingual review, observed billing and remaining safety verification are open. |

See the [evaluation report](PHASE_6_EVALUATION_REPORT.md) for the commands, artifacts and limitations.

## Expanded tracker follow-up

| Item | Latest result |
| --- | --- |
| Outcome scoring | Verified strict and graded scoring, including a synthetic wrong-slot case. |
| Intent metrics and failure analysis | Verified confusion matrix, macro F1, diagnosed refusal mismatch and multilingual regressions. |
| Component latency | Verified component distributions in the isolated simulator. |
| Entity evaluation | 12/12 authored challenge cases and 152/152 annotated pilot payloads. Official per-turn labels are unavailable. |
| Safety | 112 PostgreSQL tests passed. The takeover race now uses the real operator endpoint. Provider-private diagnostics remain unverified. |
| Cost | Fallback model cost per verified fixture recovery is zero. Sourced commercial estimate is USD 0.00003065 per successful sampled advisory. Live billed cost and measured assisted-recovery cost remain unverified. |
| Native Hindi, native Tamil and language evaluation | AI-assisted review and regression complete. Independent human ratings and sign-off are pending. |
| Postal validation | Runtime CSV integration verified using fixture data. The official national CSV endpoint returned HTTP 403, so the directory is not configured. |

The dedicated PIN follow-up reverified live carrier results and separate tri-state status, offline fixture lookup, and stale/unavailable behavior. The official national directory remains externally blocked. See [PIN verification evidence](PINCODE_SERVICEABILITY.md).
