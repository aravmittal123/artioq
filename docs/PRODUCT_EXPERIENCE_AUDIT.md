# Product experience audit

Taken on 25 December 2026 from revision `0f981db`, before the redesign. The last column says what replaced it.

## Whole site

| Finding | Result |
| --- | --- |
| The first page was a staff sign-in. A judge without a password saw nothing. | Landing page at `/` and a guest workspace |
| One long page held every feature, with no addresses for its parts | Ten console pages, each with its own link |
| One light theme, small type and little hierarchy | Design system with two themes |
| A failed request could leave an empty area | Loading, error and empty states on every page |
| Each part fetched for itself | Shared cache with cancelling and background refresh |

## Page by page

| Page before | Objective | Usability | Missing states | Accessibility and phones | API | Done |
| --- | --- | --- | --- | --- | --- | --- |
| Sign-in | Let staff in | No other way forward | Slow server not explained | Fine | `/auth/login` | Restyled, guest path, wake-up notice |
| Overview | Show recovery at a glance | Counts without definitions or trends | No date range or empty chart | Charts had no table | `/operations/overview` | Command center: 10 defined metrics, 5 charts, links to cases |
| NDR queue | Find the next case | Filters hidden among other content | Loading looked like empty | Wide table on phones | `/operations/queue` | Views, filters kept in the link, cards on phones |
| Shipment detail | Explain what happened | Raw event names | Uncertain writes looked like waiting for the customer | Focus not moved | `/operations/queue/{id}` | Journey, readable timeline, clear uncertain state |
| Conversations | Take over | Mixed into the detail pane | No inbox | Cramped | Ownership routes | Three-panel inbox |
| Voice calls | Control paid calling | Dense, and empty while off | Blockers hard to read | Wide table | `/voice/*` | Readiness list, credit bar, separate simulations |
| Integration health | Show faults | "Degraded" and "no completed scan" had no explanation | No first-scan state | Fine | `/integrations/tms` | Plain explanations, architecture map |
| Brand settings | Set rules | Form without context | No unsaved state | Fine | `/brands/{id}/policy` | One card for each brand, save and undo |
| Customer chat | Fix one delivery | Worked well | Fine | Worked at 390 px | `/recovery/*` | Restyled. Same behavior and languages. |

There was no page for trying a conversation, analytics, test evidence or guidance. All four were added.

## A fault found on the way

Integration health said "Degraded, no completed scan". Each page of 50 deliveries needed about 200 separate database statements. With a distant hosted database, one page could outlast the 15-second visit, which was then recorded as failed although pages were being saved. A page now needs one statement for each table, a visit stops cleanly between pages, and the console separates a first scan from a fault.

## Preserved features

Sync, page checkpoints, rate limits, retries, idempotent writes, reconciliation, clear confirmation, four languages, NVIDIA with fallback, STOP, takeover, reminders, timelines, brand rules, PIN checks, Sarvam safety, evaluator routes, workspace isolation, credit controls and call review. The 540 earlier tests still pass.
