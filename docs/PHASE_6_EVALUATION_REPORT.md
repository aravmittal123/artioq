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

## Closure rerun

The resumable replay completed 20 initial cases and 280 after restart, with 300
distinct journal keys. A separate hard-exit probe preserved the committed case,
discarded the uncommitted row and resumed the incomplete case. The replay rejects
a journal with a different dataset, source revision, provider configuration or split.

Both fallback and hybrid-enabled pilot runs returned 300/300 strict fixture matches,
209 verified writes, 15 opt-outs and zero duplicate, unconfirmed or prohibited PIN writes.
The hybrid run exercised the local path because no pilot turn called NVIDIA.
Two separate synthetic live advisory probes attempted four bounded requests in total.
Both returned fallback after approximately 26 seconds each. No provider token usage
was reported for these calls. Their billed cost and live model benefit remain unverified.

A separately authored nine-case entity challenge improved from 7/9 to 9/9 after
normalizing Hindi and Tamil decimal digits and recognizing the spaced Hindi PIN label.
All five annotated dates and delivery slots matched. PIN accuracy rose from 2/4
to 4/4, including rejection of an ambiguous two-PIN request. These synthetic
annotations are separate from the official pilot score.

The backend regression emits per-case JUnit evidence at
`artifacts/evaluation/phase6-final-safety.xml`. It covers STOP, stale confirmation,
cross-tenant access, takeover at dispatch, HTTP failure handling, hard exits,
reconciliation and late brand or carrier restrictions. A full Phase 6 safety
sign-off still requires an explicit trace matrix for every scenario in the brief.

### Brand and carrier evidence

A tenant admin can update a brand via
`POST /api/v1/tenants/{tenant_id}/brands/{brand_id}/policy`. The request's version
must match the stored version. The endpoint requires tenant membership, rejects
stale updates and enforces a typed language, tone and action allowlist. Proposal
and write authorization use the tenant-scoped policy. A test revoked the address
action after proposal and observed zero carrier POSTs.

A live authenticated Dellivery response reported PIN 400013 as valid and serviceable.
PINs 110001 and 560001 were valid and unserviceable. Separate India Post documents
list Bengaluru GPO under 560001 and a New Delhi booking centre under 110001.
Postal evidence is a sampled source check. Runtime delivery eligibility is checked
against the carrier before making an address proposal and again before dispatch.
Fault tests observed zero POSTs when serviceability changed or its lookup failed.

- [India Post Karnataka directory](https://www.indiapost.gov.in/sites/PostalCircles/Karnataka/Lists/PostOffices/KA_Pincode_12Nov2020.pdf#page=1)
- [India Post booking centres](https://www.indiapost.gov.in/MBE/DOP_PDFFiles/SpeedpostBkngCentres.pdf#page=2)

Hindi and Tamil now cover more opening, address, refusal and courier-status copy.
A complete bilingual review and the remaining English-only branches are open.

The final code rerun at `8a02a4c` passed 94 PostgreSQL tests with zero failures
or skips. Both 300-case simulator runs measured 47 ms median and 94 ms P95.
The machine-readable records are in `artifacts/evaluation/phase6-verified-fallback`
and `artifacts/evaluation/phase6-verified-hybrid`.

To reproduce the closure, set `$pilotZip` to the path of the authorized pilot archive
and use the same local PostgreSQL setup described above.

```powershell
python backend/scripts/benchmark_recovery.py "$pilotZip" --output artifacts/evaluation/resume-check --limit 20
python backend/scripts/benchmark_recovery.py "$pilotZip" --output artifacts/evaluation/resume-check --resume
python backend/scripts/benchmark_recovery.py "$pilotZip" --output artifacts/evaluation/hybrid-check --provider hybrid
python backend/scripts/benchmark_entities.py artifacts/evaluation/entity-check.json
python -m pytest backend/tests -q --junitxml=artifacts/evaluation/safety-check.xml
```

## Live advisory and native-language follow-up

The configured NVIDIA Nemotron 3.5 Super VL model returned HTTP 200 and an
accepted address clarification through the evaluator endpoint. The synthetic
turn contained two candidate actions. The NVIDIA request contained only fixed
intent labels, a language label, and presence flags. Dellivery was replaced by an
isolated simulator for this probe.

One provider request reported 111 input tokens and 28 output tokens. End-to-end
evaluator turn latency was 1,421 ms. The reply asked the customer to state an
action explicitly. A follow-up "yes" triggered zero simulator POSTs. This
demonstrates live advisory behavior on the sampled turn. Billed cost, commercial
equivalent pricing, and a measurable improvement across the 300-case pilot
remain unavailable.

The advisory uses a compact response shape and disables extended reasoning for
the configured Nemotron variant. [NVIDIA model documentation](https://docs.nvidia.com/nim/large-language-models/2.0.13/get-started/advanced/get-started-nemotron-3.5-super-vl)

Hindi and Tamil coverage now includes courier rejection, expired slots, shipment
changes, takeover, prepaid outcomes, AI clarifications and voice STOP. Localized
payment-link text still triggers the transcript redaction rule. PostgreSQL cases
switch from an English address proposal to Hindi or Tamil confirmation and assert
that a late courier failure comes back in the confirmation language without an
external write. Evaluator initialization defaults to English before the customer
supplies a language cue. Brand-configured chat can use native opening templates.

Independent human bilingual review remains pending. The automated assertions
verify wording selection and workflow outcomes, rather than serving as reader
sign-off.

The latest PostgreSQL regression returned 98 passed, zero failed and zero skipped.

## Safety and review follow-up

The last PostgreSQL run recorded 107 passing tests. The new cases exercised
prompt injection, an unrelated model suggestion, synthetic sensitive values,
takeover during inference and the exact opt-out phrases from the brief.
See the [safety acceptance matrix](PHASE_6_SAFETY_ACCEPTANCE.md) for observed
results and scope. The [Hindi and Tamil worksheet](MULTILINGUAL_QUALITY.md)
records the sample workflows and is ready for independent bilingual review.
Human reviewer feedback is pending.

## Expanded acceptance tracker follow-up

The strict scorer now publishes a separate graded result. A verified correct
action with incorrect annotated details receives 0.5, a strict match receives
1, and other outcomes receive 0. A synthetic wrong-slot replay produced a
strict failure and 0.5 graded credit, with a sanitized failure record.
The 300-case pilot replay had 300 strict matches and no partial matches.
The replay now measures the local turn service, action preparation, courier
adapter calls and verified write workflow. Stages can overlap and should
not be added together. These measurements are for the isolated simulator.

The baseline intent matrix had 11 unknown predictions, all gold refusals.
Code inspection found that the evaluator recognized explicit refusals using
a stricter rule that the intent-only path did not share. The two paths now
reuse that rule. The same pilot improved from 213/224 and 94.6% macro F1 to
224/224 and 100% macro F1. Coverage remained 224/300. Multilingual regression
cases verify that explicit refusal remains distinct from temporary unavailability.
The full pilot was previously inspected and is a descriptive benchmark.

The synthetic entity corpus now includes full address examples and scored
12/12. The pilot also matched all 152 annotated final write payloads. Official
per-turn entity labels remain unavailable.

The operator takeover race now exercises the authenticated takeover endpoint
while inference is pending. The test checks the human-control reply and zero
proposal, ledger, or external mutation. Private provider diagnostics remain
outside our visibility.

With 209 verified simulated recoveries and no model requests, fallback model
cost per verified recovery was USD 0. Actual billing and commercial cost for a
live model-assisted recovery remain unverified. The previously observed
live advisory did not itself carry out a recovery.

The local postal snapshot reader is implemented and fixture-tested. The
government CSV download returned HTTP 403, so the full directory was not
configured. Independent human Hindi and Tamil review is also pending.

Run artifacts are under `artifacts/evaluation`, including
`phase6-intent-final.json`, `phase6-intent-unified.json`, `phase6-entity-final.json`
and `phase6-closure-metrics`.

The final instrumented run measured 35.8 ms median and 74.6 ms P95
per simulator turn. Component median/P95 in milliseconds were 12.849/16.815
for the local turn service, 0.427/0.790 for action preparation, 0.347/13.957
for simulated courier calls, and 39.740/44.946 for the confirmed write and
verification path. PostgreSQL regression after the takeover-route test change
finished with 112 passed, zero failed and zero skipped.

## Entity annotations, provider evidence, and commercial pricing check

Reinspection of the official ZIP found five members. The conversation JSONL
contains 300 ordered lists of plain-text customer turns. Gold includes 97
case-level date/slot pairs and 55 case-level address groups with street,
landmark and PIN fields. There is no per-turn entity label attachment or
turn-level entity field. The 152 annotated final write checks and 12 synthetic
entity cases remain the measured evidence.

The synthetic assisted-recovery replay verified one simulated reschedule
after two NVIDIA requests fell back without reported token usage. Its model
cost per recovery is unknown. See
`artifacts/evaluation/phase6-assisted-cost/metrics.json`.

NVIDIA's deployment page lists DeepInfra rates for the same model of USD
0.15 per million input tokens and USD 0.50 per million output tokens. Applying
those rates to the previous successful advisory's 111 input and 28 output
tokens gives USD 0.00003065 per advisory. A scenario with exactly one such
advisory per verified recovery would have the same estimated model cost per
recovery. It is a modeled figure that excludes retries, infrastructure and
other services. No live invoice or successful model-assisted recovery with
reported token usage was observed. The executed request used the NVIDIA
developer endpoint. No paid provider was called.

- [NVIDIA deployment pricing](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b?section=deploy)
- [NVIDIA developer endpoint](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b)

The provider-side diagnostic check remains open. The published API trial
terms describe potential security and abuse-monitoring logs. The tests
verify the boundary under Artioq's control, where only enumerated labels
and presence flags are sent. Private records require authorized provider
evidence. Independent reviewer records are still pending for both languages.

- [NVIDIA API Trial Terms](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf#page=2)
- [Bilingual review record](MULTILINGUAL_QUALITY.md)
