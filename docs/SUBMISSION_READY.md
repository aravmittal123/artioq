# Submission package

**Nearly ready.** Phase 8 is live and the evaluator works. Finish the open boxes below, then submit only with the owner's go-ahead.

| Field | Value |
| --- | --- |
| Live link | <https://artioq.onrender.com> |
| Repository | <https://github.com/aravmittal123/artioq> |
| Judge guide | [docs/JUDGE_GUIDE.md](JUDGE_GUIDE.md) |
| Evaluator | `https://artioq.onrender.com/api/eval/conversations` |
| Discovery note | [docs/discovery.md](discovery.md) |
| Architecture | [ARCHITECTURE.md](../ARCHITECTURE.md) |
| AI usage | [docs/AI_USAGE.md](AI_USAGE.md) |

## Description

> Artioq rescues failed cash-on-delivery parcels in India. It reads failed deliveries from Dellivery, talks to the customer in English, Hindi, Hinglish or Tamil, and turns their reply into one exact change: a new slot, a corrected address, prepaid payment or a return. Nothing is sent without a clear yes to the offer just shown. Artioq then reads the courier's record before telling the customer it is done. STOP ends contact and is passed to the courier. Operators see every case, take over when needed, and track rescues, time and cost. Language understanding runs on local rules, so customer details never reach a model. In a local replay, all 300 sample conversations reached the expected outcome with no duplicate or unconfirmed update.

## Before submitting

- [ ] Deadline confirmed with the organiser: 26 or 27 December
- [x] Phase 8 deployed and the [public checks](PHASE_8_TEST_REPORT.md#hosted) passed
- [ ] Integration health shows a completed scan
- [x] One evaluator conversation on a disposable sandbox shipment ends in a verified change
- [ ] Scheduler token rotated and a scheduled run seen
- [ ] Guest demo opens on the live site. If the form asks for an account, say none is needed and link the [judge guide](JUDGE_GUIDE.md).
- [ ] Repository shows the deployed revision and CI is green
- [ ] Repository description and links open in a private browser window
- [ ] Owner approves the submission
