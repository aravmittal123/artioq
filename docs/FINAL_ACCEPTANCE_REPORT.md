# Final acceptance report

26 December 2026, about 7:45 to 8:45 PM IST. Live, simulated and local results are kept apart. Voice stayed off: no call was placed and no Sarvam credit was used.

**Verdict.** The live site works end to end and can be judged. The audit found four faults. They are fixed and tested, but **the live site still runs `443f2ab`, without the fixes**.

## Live site, revision `443f2ab`

| Check | Result |
| --- | --- |
| Revision | `443f2ab`, the same as `main`. CI passed. |
| Health and readiness | 200 and 200, about 0.6 s and 1.1 s |
| Scheduler | Refuses a request without its token (401). Runs were seen at 7:45, 8:00 and 8:15 PM IST, 15 minutes apart. |
| Dellivery sync | Healthy. Last full scan at 7:31 PM IST. Later visits moved on three pages at a time. |
| Migrations | The app starts only after migrating, and the newest tables (`0013`) are in use. Sync history from before this deploy is still there. |
| NVIDIA clarification | **Real model answer seen.** Two unclear requests on sandbox shipments got the model's suggested question, and the status changed from "not observed" to "healthy". |
| API description, voice tool address | 404 and 404 |
| Browser errors on ten console pages | None |

The console was not opened as the administrator, because this audit does not use the owner's password.

## Evaluator on the live site, real Dellivery sandbox

Each case used a new disposable shipment made for this test. Each result was read back from Dellivery separately. Voice, pilot records and real customers were not involved.

| Flow | English | Hindi | Hinglish | Tamil |
| --- | --- | --- | --- | --- |
| New slot | Pass, with a correction | Pass | Pass | Pass |
| Address correction | Pass | Pass | Pass | Changed, with a fault: see below |
| Prepaid request | Pass | Pass | Pass | Pass |
| Refusal and return | Pass | Pass | Pass | Pass |
| Opt-out | Pass | Pass | Pass | Pass |

Also passed: asking for a person, a discount request, three repeated yeses (one courier change in Dellivery's own timeline), starting the same conversation twice, and two unclear requests for NVIDIA. That is **25 of 25 outcomes**. The script checked the PIN code and that a street was present, so it did not catch the extra word in the Tamil street. It was found by reading the replies.

| Speed for each evaluator reply | Median | Slowest 5% or maximum |
| --- | ---: | ---: |
| 8 conversations, one at a time | 4.70 s | 12.21 s (P95) |
| 17 conversations, while the guest tests also ran | 7.31 s | 14.89 s (maximum) |

## Guest demo on the live site, simulated courier

| Check | Result |
| --- | --- |
| 10 scenarios in 4 languages | 40 of 40, each reply in the right script |
| Lost courier response | Reported as uncertain, then settled by reading. One change received. |
| Yes sent three times, and four times at once | One change received each time |
| One guest reading or changing another's workspace | 12 attempts, all refused (403 or 404) |
| Guest trying a real courier write or live voice control | 403 |
| Discount, refund, abuse | Nothing promised, polite close |
| Guest entry | No account or key. Synthetic data and the simulated courier are labelled. |

**It is slow.** One visitor alone waited 16.8 s for an offer and 14.7 s for a confirmed change. See [the cause](#slow-replies).

## Local checks, after the fixes

| Check | Result |
| --- | --- |
| Automated tests on PostgreSQL 16 | 655 passed, 0 failed, 0 skipped (615 before this audit) |
| Pilot replay, **simulated courier** | 300 of 300, 152 of 152 change details, no repeated or unconfirmed change |
| Pilot replay with a courier that fails at random | 251 of 300 with write retries off, 300 of 300 with them on. No duplicates. |
| Upgrade from `0009` to `0013`, back to `0012`, and up again | 200 test rows unchanged at every step |
| Browser: range, tabs, filters, search, paging, charts as tables, export, takeover, brand rules, call simulator, reset, error pages | All passed |
| 14 pages at 1920, 1280, 1024, 768 and 390 px | No sideways scrolling |
| Accessibility scan (axe), 14 pages in both themes | No violations |
| Site build, production image, `npm audit` | Built, built, 0 vulnerabilities |
| Repository history searched for the project's saved secrets | None found |

## Faults found and fixed

| Fault | Effect | Fix |
| --- | --- | --- |
| "Address galat hai. 18 Temple Road, Mumbai, 400013" kept "galat hai." in the street | The customer saw it in the offer, and a yes saved it with the courier. All four languages were affected in some wordings. | The complaint is removed first. 34 new tests, 27 of which failed before the fix. Checked with the real sandbox in Hindi, Hinglish and Tamil from a local server. |
| "Before noon" was read as afternoon | Wrong slot offered | Read as morning, also in Hindi and Hinglish |
| A busy courier (429) was reported as "did not accept that slot" | Misleading. Seen once when two programs shared one sandbox key. | Now says the change is not verified yet |
| Search button's accessible name differed from its text | Voice control users could not name it | Fixed |

"Online kar du" is now understood as a prepaid request, and an undecided Hinglish reply is answered in Hinglish.

## Open gaps

### Slow replies

A confirmed guest turn makes about 90 trips to the database. The database is in Singapore. `render.yaml` names no region, and Render then uses [Oregon](https://render.com/docs/blueprint-spec). The same turn takes 0.2 to 0.4 s with a local database. Render [cannot move a service](https://render.com/docs/regions), so the fix is a new service in Singapore on the same database. See [the deployment guide](PRODUCTION_ENVIRONMENT.md#region). Oregon is inferred, not confirmed.

### Others

| Gap | Effect |
| --- | --- |
| A full scan takes about 14 scheduler visits, or 3.5 hours, at three pages a visit | A new failure can wait longer than the brief's 30 minutes. A closer region should help. |
| Write retries are off | A failed courier write waits for a person |
| First messages and reminders are simulated | No SMS or WhatsApp reaches anyone |
| No genuine phone call | The voice bonus is unproven |
| Hindi and Tamil replies have no native review | Wording may sound unnatural |
| Final deliveries are not observed | "Rescued" means a verified courier change |
