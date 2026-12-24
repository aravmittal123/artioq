# Artioq architecture

```mermaid
flowchart LR
  Customer[Customer web chat] --> API
  Judge[Evaluator API] --> API
  Sarvam[Sarvam voice agent, off] --> API
  Operator[Operations console] --> API
  API[FastAPI] --> Engine[Recovery engine]
  Engine --> DB[(PostgreSQL)]
  Engine --> TMS[Dellivery TMS]
  Jobs[Worker or scheduler] --> DB
  Jobs --> TMS
```

FastAPI serves the API and the React console from one origin. PostgreSQL holds all state, including the job queue. Alembic owns the schema.

## A customer turn

Every channel uses `recover_turn` in `evaluator.py`.

1. `recovery.py` locks the conversation and works out the decision. `recovery_policy.py` handles STOP, confirmation, abuse and requests for refunds or discounts. `recovery_intent.py`, `recovery_language.py` and `recovery_address.py` read the request.
2. A request becomes a **proposal** tied to the conversation's current revision. Any correction raises the revision, so an old yes cannot confirm a new offer.
3. A yes counts only if every word is a known agreement word. "Yes, but in the evening" changes the offer.
4. A confirmed proposal goes to the write path below. Anything unclear leads to a question or a person.

## A courier write

1. `tms_writes.py` or `evaluator_actions.py` saves the intent and a follow-up job in one transaction.
2. Ownership, consent, revision and STOP are checked again just before sending.
3. One request goes out with an idempotency key.
4. Artioq reads the shipment. Only a match counts as verified.
5. If the result is unclear, the job reads again later. After three unsuccessful checks the timeline asks for human review.

STOP works the same way through `courier_opt_out.py`. Local contact ends first, whatever the courier answers.

`TMS_RETRY_WRITES` allows the same request to be resent with the same key. It is off by default.

## Jobs

Local Docker runs `app.worker` continuously. The free hosted plan has no worker, so cron-job.org calls `/internal/run-jobs`, which finishes due jobs and ingests a few pages of failed deliveries. Jobs are claimed with `FOR UPDATE SKIP LOCKED` and a lease, so two runners never take the same one.

`tms.py` limits requests through a shared PostgreSQL budget: 30 a minute for each key, with 5 kept free for customer turns.

## Data and access

- Every business row has a tenant ID, and staff access is checked through membership.
- A customer link holds an expiring token. Only its hash is stored.
- An evaluator's courier key is encrypted. Each evaluation has its own workspace.
- Customer names and phone numbers from Dellivery are dropped on arrival. Only the preferred language is kept.
- Customer messages are stored as decisions, not words.

## Outbound voice

Sarvam would run the phone line and speech. Artioq makes every decision.

1. `voice_live.py` checks eligibility, reserves credit and saves the intent before `sarvam.py` sends one request.
2. During the call, the agent calls `voice_tools.py`. Each request belongs to one call.
3. Confirmed changes use the same write path. By default a spoken yes goes to a person.
4. A job reads Sarvam's record to settle status, duration and cost. An unclear call is never repeated.

`voice_calls.mode` separates `live` from `simulator`. A simulated confirmation cannot reach the courier.

## Lock order

Conversation, `voice_control`, job, then `voice_calls`. Async routes never await while holding a lock.
