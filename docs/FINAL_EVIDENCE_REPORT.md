# Final evidence report

27 December 2026. The live site ran `a7b12fe` during every hosted check. Revision `36c1f0b` adds the public chat page and does not change the recovery engine. The local tests ran on `68a462a`. Voice stayed off. No real shipment was changed and nobody was contacted.

## Conversation audit, local, evening of 27 December

957 passed, 0 failed, 0 skipped on `e1ac76c`, on PostgreSQL 16 with stand-ins for every outside service. Conversations that the code had not seen passed 478 of 500, 426 of 500, 58 of 80 and 28 of 40 on their first run. The causes were then fixed. Defects, limits and speed are in [the adversarial evaluation](ADVERSARIAL_EVALUATION.md). The pilot replay was not repeated, because the pilot file is not in the repository. Nothing in this section has run on the live site.

The rest of this report describes the earlier revisions it names.

## Automated tests, local, `68a462a`

733 passed, 0 failed, 0 skipped, on PostgreSQL 16 with stand-ins for every outside service. That includes 56 address correction cases and 41 scheduling cases. The pilot replay was not repeated. Its 300 of 300 is from `efb3621`, used a simulated courier, and does not predict accuracy on hidden tests.

Run the suite with `--junitxml`, then `python backend/scripts/build_evidence.py --tests <files>`.

## Courier errors

The live totals at 3:48 PM IST were 419 requests, 46 repeats, 45 server errors and no rate-limit replies.

| Question | Answer |
| --- | --- |
| Are these 45 lost requests? | No. Each is one failed attempt. A read is tried up to four times, and a page that still fails is read again on the next visit. |
| How many recovered, and how many failed for good? | **Unknown.** Only totals are stored, not how each request ended. |
| Why 46 repeats and 45 errors? | Only HTTP 500 is counted as a server error. At least one repeat followed something else, such as a dropped connection. |
| Did a visit fail? | Yes. The last one was at 12:15 PM IST. Its cause was not stored. Later visits succeeded. |
| How is it now? | Healthy at 4:15 PM IST. That visit met one more server error, repeated the request and finished normally. |

A separate read-only sample made 40 reads: 39 worked first time, 1 recovered on a repeat, 0 failed for good. Rate limits and the scheduler were not changed.

## NVIDIA clarification

"Should I pay online or reschedule?" was sent once about a new disposable parcel. The reply was the model's suggestion, "Would you like to request a prepaid link first?", after 5.84 s. Health went from out of date to healthy at 3:49 PM IST. It had not changed after the opening message, and clear requests did not change it later. The parcel stayed as it was.

Six new tests require a usable provider answer before health turns healthy. A refused key, a rate limit, a server error, an empty answer or an unrelated suggestion marks it degraded.

## Genuine Telegram test

| Item | Proof |
| --- | --- |
| Courier change: 28 December, evening, saved at 3:21 PM IST | **Read from Dellivery separately** |
| Telegram accepted a message six seconds later | **Seen in the live site's public status** |
| The customer's explicit yes, and resolved status | Reported by the owner from the console |
| Number of messages in and out | Not collected |
| Forged webhook calls get 401 | **Checked on the live site** |
| Approved accounts, repeated webhooks, separate metrics | Local tests: 11, 3 and 2, all passed |
| Hindi, Hinglish and Tamil over genuine Telegram | **Not run** |

Dellivery's record does not name the channel. The parcel was matched by time: 136 parcels were checked, one fits, and older open pages were not searched.

## Speed

| Hosted, revision `a7b12fe` | Samples | Median | Slowest |
| --- | ---: | ---: | ---: |
| Evaluator: start a conversation | 8 | 5.13 s | 5.61 s |
| Evaluator: reply that changes the real sandbox | 7 | 11.34 s | 14.54 s |
| Evaluator: other replies | 11 | 4.58 s | 6.78 s |
| Guest chat: first message | 8 | 5.22 s | 5.42 s |
| Guest chat: offer | 8 | 8.19 s | 10.45 s |
| Guest chat: confirmed change, simulated courier | 8 | 14.86 s | 18.33 s |

| Local, revision `68a462a`, simulated courier | Samples | Median | P95 |
| --- | ---: | ---: | ---: |
| Guest chat: first message | 40 | 22.0 ms | 24.4 ms |
| Guest chat: request answered with an offer | 40 | 35.1 ms | 37.7 ms |
| Guest chat: confirmed change, read back | 40 | 61.6 ms | 68.4 ms |

Local figures leave out the network and the distant database, so customers never see them. Repeat them with `backend/scripts/measure_guest.py`.

All eight hosted evaluator conversations reached the right result on new disposable parcels: one address, three schedules, a prepaid request, a return, an opt-out and a refused discount.
