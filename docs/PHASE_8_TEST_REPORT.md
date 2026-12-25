# Phase 8 test report

Run on 25 December 2026 (IST) on Windows with Python 3.12 and isolated local PostgreSQL 16. Hosted checks are listed separately below. No call or paid request was made.

## Local doubles

Dellivery and Sarvam were replaced by in-memory stand-ins.

| Check | Result |
| --- | --- |
| Inherited suite at `211c298` | 315 passed |
| Full suite after this work | 528 passed, 0 failed, 0 skipped |
| Frontend production build | Passed |
| Production image from `Dockerfile.render` | Built. Started with production settings and answered every probe correctly. |
| Upgrade from the hosted revision's schema (`0009`) to `0012` | Rows kept. Schema identical to a fresh install. |
| Web chat in a browser | Address offer in English, prepaid flow in Tamil at phone width |
| Console in a browser | Overview with new metrics. Sign-in page loads under the production content policy with no errors. |
| npm audit | 0 vulnerabilities |
| Python packages against OSV | Known advisories in Starlette, PyJWT, cryptography and pytest. All four upgraded. A second check of the 44 installed packages found none. |

## Real Dellivery sandbox, from this computer

The Phase 8 code ran locally with the project's own sandbox key. This is live courier evidence, but not hosted evidence.

| Check | Result |
| --- | --- |
| Read-only sync | 2,013 failed deliveries in 41 pages. One run hit its time limit and the next continued from the same page. No duplicates. |
| Evaluator conversations on 8 new disposable shipments | 8 of 8 passed, each confirmed by a separate read of the shipment |
| Covered | English correction, Hindi and Tamil slots, address, Hinglish prepaid, Tamil return, STOP, refused discount |
| Invalid courier key | Refused with 401 |
| Time for each request | 27 requests, median 1.78 s, P95 3.51 s |

The check showed that most Hinglish replies fell back to English. They are now written in Hinglish, and a test requires every message in all four languages.

## NVIDIA

Two synthetic requests succeeded, taking 2.6 s and 2.1 s and using 280 tokens in total. Only intent labels were sent. The key and `nvidia/nemotron-3.5-super-vl-120b-a12b` both work.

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

## Hosted

Run on 25 December at about 4:45 PM IST against <https://artioq.onrender.com>, revision `e6bc6f5`. Revision `6ed1441`, which only treats blank settings as defaults and edits a comment, was on GitHub but not yet deployed.

| Check | Result |
| --- | --- |
| `/api/v1/system/info` | Phase 8, revision `e6bc6f5` |
| `/health`, `/health/ready` | 200. The app started, so its migrations ran. |
| `/openapi.json`, `/docs` | 404 |
| Scheduler without its token | 401 |
| Evaluator with an empty body, and with an invalid courier key | 422 and 401 |
| Sarvam tool addresses with voice off | 404 |
| Security headers | Content policy, HSTS, no framing, no sniffing |
| `backend/scripts/acceptance.py` on 8 new disposable sandbox shipments | 8 of 8 passed, each confirmed by a separate courier read |
| Time for each evaluator request | 27 requests, median 6.46 s, P95 16.88 s |

**Hosted replies are slow.** The same script took a median of 1.78 s with a local database. `/health` answers in about 0.45 s and `/health/ready`, which adds a small database check, in about 0.97 s. The database is in Singapore. The likely cause is that Render runs in a distant region, so every query crosses it. The Render region has not been confirmed.

Not seen: the signed-in console, the Render and Neon dashboards, scheduler history, and a completed full sync. These need the owner's sign-in.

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

Anything hosted in this revision, a genuine call, the Sarvam agent, real speech, provider billing, load beyond a few simultaneous requests, and native-speaker review.
