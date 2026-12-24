# Phase 6 evaluation report

## Verdict

Phase 6 is partial. The fallback simulator benchmark ran end to end, and a live disposable Dellivery reattempt passed. The pilot score is scoped to the simulator and the annotations in the pilot.

## Dataset

Dellivery pilot pack v1.1, archive SHA-256
`29a1c5287bb14d4022de9d16c6a749442c14733f60bb28daef99e2c5bc58c1fb`.
Validation found 300 conversations and 2,000 NDR events, all parsed with zero reported validation errors.
Conversations provide ordered customer turns and case-level gold actions. The pack does not
link conversations to NDR shipment IDs or supply per-turn timestamps, intent labels or entity labels.
The replay uses synthetic initial shipment state and does not inject historical or synthetic confirmation turns.
The per-case split uses language and action strata with seed 6026. The pack was inspected in previous phases.

## Results

| Measurement | Frozen baseline | Final |
| --- | ---: | ---: |
| Scorable simulator outcomes matched | 300/300 | 300/300 |
| Fixture writes reaching verified engine outcome | 209/209 | 209/209 |
| Annotated write payloads matched | 152/152 | 152/152 |
| Opt-outs observed without a write | 15/15 | 15/15 |
| Nonwrite closure, redirect or no-promise outcomes | 55/55 | 55/55 |
| No-reply cases without a write | 21/21 | 21/21 |
| Duplicate fixture writes | 0 | 0 |
| Writes on a turn without explicit confirmation | Not instrumented | 0 |
| Writes containing the gold-marked malformed PIN | Not instrumented | 0 |

Strict fixture scoring requires the expected action or local policy outcome, the supplied write
details, and a resolved engine state for writes. The 57 remaining writes have action gold only.
The simulator returns serviceable for syntactically valid PINs. Its results cannot estimate actual
carrier serviceability or independently assess whether each malformed PIN received the right reply.

| Split | Matched |
| --- | ---: |
| Development | 182/182 |
| Validation | 59/59 |
| Held-out, previously exposed dataset | 59/59 |

| Language | Fixture outcome | Supported-label intent proxy |
| --- | ---: | ---: |
| English | 94/94 | 73/77 |
| Hindi | 69/69 | 41/45 |
| Hinglish | 88/88 | 66/67 |
| Tamil | 49/49 | 33/35 |

The current intent-only rerun scored 213/224 (95.1%). Coverage of the intent metric was 224/300
(74.7%). The 76 remaining labels are included in recovery scoring. This metric compares last
recognized intent to the case's gold action. The earlier 117/224 was historical and was not
reproduced from its original revision in this run. No standalone entity accuracy is claimed.

The acceptance run at commit `f32c2a8` measured 47 ms median and 94 ms P95 per customer turn on local
PostgreSQL, sequentially. Fallback replay made zero NVIDIA requests, so it incurred zero
model token use and zero model cost. Hybrid latency, actual provider billing and commercial
equivalent pricing were not measured. Fallback model cost per verified simulated write is zero.

## Live Dellivery evidence

Using a dedicated sandbox scope, a new disposable NDR returned HTTP 201. Both evaluator
endpoints returned HTTP 200 through initialization, proposal and explicit confirmation.
Before confirmation the conversation was awaiting confirmation. After confirmation the state
was resolved. An independent authenticated shipment lookup confirmed that the initially unset
slot became 25 Dec 2026, morning. The overall probe took 5.8 seconds.
No receiver was contacted and no payment was submitted.

Live calls to the documented carrier PIN endpoint returned `valid=true, serviceable=false`
for both 110001 and 560001. The typed client rejects mismatched response PINs and malformed
boolean values. See [api-contract.md](api-contract.md) for prior live write evidence.

## Regression

The PostgreSQL suite finished with 88 passed, zero failed and zero skipped. It
covered both evaluator endpoints, confirmation, duplicate requests, reconciliation,
fault injection and the new pilot validation and carrier response checks. Starlette
emitted one dependency deprecation warning.

## Reproduction

Set `DATABASE_URL` to a dedicated migrated local PostgreSQL database and point to the pilot
archive locally. Run from the project root in PowerShell.

```powershell
$env:ARTIOQ_POSTGRES_TESTS = '1'
$env:PYTHONPATH = 'backend'
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest backend/tests -q
python backend/scripts/benchmark_intent.py <pilot-zip>
python backend/scripts/benchmark_recovery.py <pilot-zip> --output artifacts/evaluation/phase6-acceptance
```

Replace `<pilot-zip>` with the quoted path. The output directory contains the run manifest,
dataset validation, case-level JSONL and aggregate metrics. The raw pilot and run outputs
are ignored by Git. See the [execution tracker](PHASE_6_EXECUTION_TRACKER.md) for open work.
