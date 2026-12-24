# Phase 8 test report

Run on 25 December 2026 (IST) on Windows with Python 3.12 and isolated local PostgreSQL 16. No hosted write, courier write, call or paid request was made.

## Local doubles

Dellivery and Sarvam were replaced by in-memory stand-ins.

| Check | Result |
| --- | --- |
| Inherited suite at `211c298` | 315 passed |
| Full suite after this work | 526 passed, 0 failed, 0 skipped |
| Frontend production build | Passed |
| Production image from `Dockerfile.render` | Built. Started with production settings and answered every probe correctly. |
| Upgrade from the hosted revision's schema (`0009`) to `0012` | Rows kept. Schema identical to a fresh install. |
| Web chat in a browser | Address offer in English, prepaid flow in Tamil at phone width |
| Console in a browser | Overview with new metrics. Sign-in page loads under the production content policy with no errors. |
| npm audit | 0 vulnerabilities |
| Python packages against OSV | Known advisories in Starlette, PyJWT, cryptography and pytest. All four upgraded. A second check of the 44 installed packages found none. |

## Pilot replay

The client's 300 sample conversations, run through the real evaluator routes with a simulated courier that accepts every valid PIN.

| Measure | Result |
| --- | ---: |
| Expected outcome reached | 300 of 300 |
| English, Hindi, Hinglish, Tamil | 94, 69, 88, 49, all matched |
| Writes verified by the engine | 209 |
| Annotated write details matched | 152 of 152 |
| Opt-outs passed to the courier | 15 of 15 |
| Duplicate or unconfirmed writes | 0 |
| Model requests and cost | 0 |

**Read this carefully.** The rules were developed with this sample in view, so the score does not predict accuracy on new customers.

`test_unseen_phrasing.py` holds phrases written separately from the sample, though by the same author as the rules. Its first run failed 22 of 176 checks. All now pass after fixes, so it is a regression set and no longer an unseen one. A fair measure needs new messages from real speakers.

## Speed

Local only. Network, hosted database and real courier time are excluded.

| Step | Samples | Median | P95 |
| --- | ---: | ---: | ---: |
| Whole evaluator turn | 499 | 60.2 ms | 114.3 ms |
| Recovery engine | 499 | 19 ms | 28 ms |
| Confirmed write with read-back | 209 | 53 ms | 69 ms |

Speech latency has not been measured.

## Hosted, read only

`/health` and `/health/ready` answered 200. The site reports phase 5, the evaluator answers 404 because it is disabled, there are no voice routes, and `/openapi.json` is public. None of this work is deployed.

## Found and fixed

| Problem | Fix |
| --- | --- |
| STOP was recorded in Artioq but never sent to Dellivery | Sent once, checked by reading, finished by a job if needed |
| Everyday replies outside the sample were misread, such as "ok, please confirm", weekday names and full addresses | New language and address rules |
| "Yes, but in the evening" lost the agreed day | The day is kept and the new offer is read back |
| Web chat could not complete address, prepaid or return changes | Uses the same path as the evaluator |
| The hosted plan never ingested failed deliveries, and finished one job for each scheduler visit | Bounded ingestion and all due jobs on each visit |
| The opening message was always English | Uses the customer's listed language |
| The console had no rescue rate, time or cost | Added, counting verified changes only |
| Sign-in could be guessed without limit and revealed which accounts exist by timing | Limited, with equal work for unknown accounts |
| The API description was public in production, and security headers were missing | Hidden and added |
| A new async route could freeze the server while waiting for a lock. Found by a hanging test, before release. | Locks are never held across a wait |
| CI skipped the PostgreSQL tests | CI is set to run all of them. Not run yet, because nothing is pushed. |

While the opt-out code was being written, one test lacked a stand-in and probably sent one opt-out request to the Dellivery sandbox, with a made-up key and AWB. Such a request can only be refused. Tests now fail if they try to reach any outside service.

## Not tested

Anything hosted in this revision, a real opt-out from a conversation, a genuine call, the Sarvam agent, real speech, provider billing, load beyond a few simultaneous requests, and native-speaker review.
