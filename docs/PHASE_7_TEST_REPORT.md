# Phase 7 test report

Run on 24 December 2026 (IST) on Windows with Python 3.12.10 and isolated local PostgreSQL 16. Sarvam and Dellivery were replaced by local doubles. No external call, paid request or production change was made.

| Check | Result | Evidence |
| --- | --- | --- |
| Inherited baseline at `ed8650a` | 122 passed, 0 failed, 0 skipped | `phase7-claude-baseline.xml` |
| Full suite after this work | 315 passed, 0 failed, 0 skipped | `phase7-sarvam-1.xml` to `-5.xml` |
| Same suite without PostgreSQL, as CI's first step runs it | 113 passed, the PostgreSQL tests skipped | Run before the last PostgreSQL-only test was added |
| Frontend production build | Passed | `npm --prefix frontend run build` |
| Fresh migration to `0011_voice_live` | Passed on every test database | |
| Upgrade from `0010`, downgrade and re-upgrade | Passed with simulated calls and conversations preserved | `test_voice_migration.py` |
| Console in Chromium | Loaded at 1280 and 390 pixels wide with no page errors, failed API requests or horizontal overflow | Local synthetic records |

Evidence files are in `artifacts/evaluation/`, which Git ignores.

## Coverage

| Area | Tests | Notes |
| --- | ---: | --- |
| Sarvam contract | 36 | Responses use documented field names. Timeouts, bad bodies and 5xx replies are synthetic faults. |
| Lifecycle, eligibility, credit, webhook, access | 74 | Includes worker crash before and after the request, competing workers, competing reservations, lost database connections, late results and conflicting provider records. |
| Workflows, attacks, languages | 81 | Real recovery engine. English, Hindi, Hinglish and Tamil rescheduling, address, landmark, prepaid, refusal, STOP, takeover, chat during a call, replay, session reuse, injection and courier faults. |
| Migration | 2 | |

As a check on the tests, eight safety guards were removed one at a time in scratch copies. The suite failed each time.

## Found and fixed

- Two call events could share a timestamp and appear in the wrong order.
- Review found that an offer changed by chat between two locks could have been confirmed by an earlier spoken yes. The revision is now compared again after the lock.
- Review found lock orders that could deadlock between the worker, webhook and operator review. All now lock the credit record first.

## Latency

Local measurement only: 20 tool turns took a median of 39 ms and at most 47 ms. A confirmed update against the local courier double took 79 ms. These exclude the network, hosted database, real courier and NVIDIA. Speech latency has not been measured.

## Not tested

A genuine call, Sarvam credentials, real transcript format, provider billing, hosted tool reachability, spoken quality in any language, and native-speaker review.
