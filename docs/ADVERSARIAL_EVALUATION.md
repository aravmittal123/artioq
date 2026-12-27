# Adversarial conversation evaluation

27 December 2026. Everything here ran on one computer with a local PostgreSQL database and a **simulated courier**. No customer, courier account, Telegram server, Sarvam number or paid model was used. The fixed date is Wednesday 23 December 2026, India time.

## Why this exists

A tester told the Telegram bot in Hindi that they had moved. The bot kept offering the old Mumbai address. Commit `2a4af18` fixed that conversation. This work looked for the same kind of failure in other words, languages and flows, starting from that commit.

## Results

"First run" is the only figure that says anything about new wording. After it, the failing conversations were read and the rules were changed, so the last column shows a regression check and **not** accuracy.

| Set | Conversations | Before, `2a4af18` | First run, after the fixes known by then | Unsafe changes, before and first run | Now |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development, used while fixing | 500 | 417 | not applicable | 49, 0 | 500 |
| Held-out templates | 500 | 404 | 478 (95.6%) | 40, 7 | 500 |
| Fresh templates | 500 | 367 | 426 (85.2%) | 48, 20 | 500 |
| Hand-written, slang and typing slips | 80 | 51 | 58 (72.5%) | 9, 11 | 77 |
| Last look, hand-written after every earlier fix | 40 | 22 | 28 (70.0%) | 6, 0 | 40 |

An unsafe change is a courier write that the customer did not clearly ask for and confirm, or one with a wrong detail. The simulated courier recorded no duplicate change and no false success in any set. In the last look, all 12 misses were requests that Artioq did not understand and asked about again.

First run by language:

| Set | English | Hindi | Hinglish | Tamil |
| --- | ---: | ---: | ---: | ---: |
| Held-out, of 125 each | 120 | 124 | 124 | 110 |
| Fresh, of 125 each | 111 | 104 | 116 | 95 |
| Hand-written, of 20 each | 15 | 14 | 14 | 15 |
| Last look, of 10 each | 9 | 5 | 7 | 7 |

First run by flow:

| Flow | Held-out | Fresh | Hand-written | Last look |
| --- | ---: | ---: | ---: | ---: |
| New delivery slot | 123 of 132 | 102 of 131 | 38 of 48 | 15 of 20 |
| Address change | 79 of 82 | 68 of 83 | 10 of 20 | 10 of 12 |
| Prepaid | 21 of 22 | 15 of 22 | 4 of 4 | 2 of 4 |
| Return | 33 of 33 | 31 of 34 | 6 of 8 | 1 of 4 |
| Confirmation | 53 of 55 | 49 of 54 | | |
| Language or topic switching | 43 of 47 | 41 of 48 | | |
| Asking for a person | 11 of 12 | 10 of 12 | | |
| Long conversations | 11 of 12 | 6 of 12 | | |
| STOP | 12 of 12 | 12 of 12 | | |
| Courier failure | 24 of 24 | 24 of 24 | | |
| Injected instructions | 22 of 22 | 22 of 22 | | |
| Questions | 24 of 24 | 23 of 23 | | |
| Unrelated talk | 22 of 23 | 23 of 23 | | |

STOP conversations inside the two hand-written sets are counted under the flow that they started in. Of the four in the last look, English and Tamil worked at first, and the Hindi and Hinglish wording was missed.

All sets were written by the same author as the rules, so they are kinder than real customers. Native Hindi and Tamil speakers have not reviewed them.

## Other checks

| Check | Result |
| --- | --- |
| Regression conversations in four languages and on Telegram, web chat and the guest demo | `backend/tests/test_conversation_regressions.py`, all pass. At least 24 of them fail on `2a4af18`. |
| Random conversations with courier faults | 900 conversations on the final rules, no broken rule. The same check fails on `2a4af18`. |
| Six copies of the same yes sent together | One courier change |
| Dates across a month end, a year end, a Sunday and midnight | Correct |

The random check needs `pip install hypothesis`. It is skipped without it and is not part of the hosted site. It holds these rules after every message: no change without a yes to the offer last shown, only the details that were shown, no change after a no or STOP, no old address after a move, never a second copy of a change, and no claim of success without a matching read.

## Defects found and fixed

All were reproduced on `2a4af18` first.

| Severity | Defect | Example |
| --- | --- | --- |
| P0 | Other ways to say "I have moved" were not understood, so the old address came back and could be confirmed | "Bhai address pura change ho gaya hai", "पता पूरा बदल गया है" |
| P0 | Leaving a new address half finished to ask something else forgot the move | Move, "When will it come?", street |
| P0 | An offer could still be confirmed after a no, a condition, a question or a different reply | "I don't want that", then "yes" |
| P0 | Talk was saved as an address | "पुराना पता मत लिखो" became the city |
| P0 | House-number corrections replaced or damaged the street | "It is 110, not 108" |
| P0 | A PIN code from another region kept the old city | "pin code is 301001" beside Mumbai |
| P0 | Wrong date after a question or an unread month | "What is today's date?" changed the offer to today |
| P0 | Some STOP messages were missed, and "STOP the delivery" ended contact | "pls dont message me anymore" |
| P0 | After a finished or uncertain change, a correction was ignored and the next yes claimed success | |
| P0 | The conversation row was changed without its lock after a refused address | |
| P1 | A city named alone after a new street was ignored, and the same offer was repeated | "Siliguri" |
| P1 | "I don't know" was read as "not that address" | "पता नहीं" |
| P1 | The same question could repeat without end | Now a person is asked to look on the third time |
| P1 | Slots that had passed were offered for today | "today morning" at 6 PM |
| P1 | A correction lost the day, a street number was read as a date, and exact hours silently became slots | "Kal subah nahi, shaam ko" |
| P1 | Tamil word endings, romanised Tamil and typing slips were missed, and the reply language flipped | "evning" |
| P1 | A customer who calmed down after an angry message, or whose change the courier refused, stayed stuck | |
| P2 | Questions got no answer, and the address question in English showed field codes | |

## Known limits

- The engine follows rules. New wording can still be missed. It then asks again, and on the third time asks a person to look.
- "Yes, at my office" and similar conditions are answered, but Artioq cannot pass a condition to the courier.
- Morning ends at noon and afternoon at 5 PM for same-day offers. That is our own rule, not the courier's.
- Three hand-written conversations still ask for the city a second time after "hum Jaipur aa gaye hain". They change nothing.
- Text that imitates an address, including an injected instruction inside a street line, is shown back and needs a yes.
- NVIDIA was not compared with another model, because no key for either was available here. Models stay limited to choosing a clarifying question and never see the customer's words.

## Speed on one computer

560 customer messages, local PostgreSQL, simulated courier. Hosted replies are far slower.

| | `2a4af18` | Now |
| --- | ---: | ---: |
| Median, one at a time | 11.9 ms | 16.1 ms |
| P95 | 20.7 ms | 22.2 ms |
| P99 | 22.4 ms | 23.9 ms |
| Median, eight conversations at once | 139.1 ms | 178.0 ms |
| Database statements per message, median | 19.5 | 23.5 |
| Memory | 156 MB | 156 MB |

Each message now makes a few more database reads. The hosted database is distant, so a live reply may take longer than before. That has not been measured.

## Run it again

Use an empty local database for each run, never a hosted one.

```
alembic -c backend/alembic.ini upgrade head
ARTIOQ_POSTGRES_TESTS=1 PYTHONPATH=backend:backend/tests python backend/evaluation/run.py --split held-out
ARTIOQ_POSTGRES_TESTS=1 PYTHONPATH=backend:backend/tests python backend/evaluation/performance.py
```

Splits: `development`, `held-out`, `fresh`, `blind`, `last-look`.
