# Submission package

**Not ready to submit.** The hosted site runs an old revision with the evaluator off. Submit only after the approved deploy passes its checks and the owner gives the go-ahead.

| Field | Value |
| --- | --- |
| Live link | <https://artioq.onrender.com> |
| Repository | <https://github.com/aravmittal123/artioq> |
| Evaluator | `https://artioq.onrender.com/api/eval/conversations` |
| Discovery note | [docs/discovery.md](discovery.md) |
| Architecture | [ARCHITECTURE.md](../ARCHITECTURE.md) |
| AI usage | [docs/AI_USAGE.md](AI_USAGE.md) |

## Description

> Artioq rescues failed cash-on-delivery parcels in India. It reads failed deliveries from Dellivery, talks to the customer in English, Hindi, Hinglish or Tamil, and turns their reply into one exact change: a new slot, a corrected address, prepaid payment or a return. Nothing is sent without a clear yes to the offer just shown. Artioq then reads the courier's record before telling the customer it is done. STOP ends contact and is passed to the courier. Operators see every case, take over when needed, and track rescues, time and cost. Language understanding runs on local rules, so customer details never reach a model. In a local replay, all 300 sample conversations reached the expected outcome with no duplicate or unconfirmed update.

## Before submitting

- [ ] Deadline confirmed with the organiser: 26 or 27 December
- [ ] Phase 8 deployed and every [post-deploy check](PRODUCTION_ENVIRONMENT.md#checks-after-a-deploy) passed
- [ ] One evaluator conversation on a disposable sandbox shipment ends in a verified change
- [ ] Scheduler token rotated and a scheduled run seen
- [ ] A judge account works, if the form asks for one. Never put its password in the repository.
- [ ] Repository shows the deployed revision and CI is green
- [ ] Repository description and links open in a private browser window
- [ ] Owner approves the submission
