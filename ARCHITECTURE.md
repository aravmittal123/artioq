# Artioq architecture

```mermaid
flowchart LR
  Customer[Customer web chat] --> API
  Judge[Evaluator API] --> API
  Sarvam[Sarvam voice agent, off] --> API
  Operator[Operations console] --> API
  Guest[Guest demo] --> API
  API[FastAPI] --> Engine[Recovery engine]
  Engine --> DB[(PostgreSQL)]
  Engine --> TMS[Dellivery TMS]
  Engine --> Sim[Simulated courier, guests only]
  Jobs[Worker or scheduler] --> DB
  Jobs --> TMS
```

FastAPI serves the API and the React site from one origin: a public landing page, the guest entry, the console and the customer chat. PostgreSQL holds all state, including the job queue. Alembic owns the schema.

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

```mermaid
sequenceDiagram
  participant C as Customer
  participant A as Artioq
  participant D as PostgreSQL
  participant T as Dellivery
  C->>A: Yes to the current offer
  A->>D: Save the change and a follow-up job
  A->>T: Send once, with an idempotency key
  alt Answer arrives
    A->>T: Read the shipment
    A->>D: Verified if it matches
  else Answer is lost
    A->>D: Uncertain
    A->>T: Later, read only
    A->>D: Verified, or ask a person
  end
```

## Jobs

Local Docker runs `app.worker` continuously. The free hosted plan has no worker, so cron-job.org calls `/internal/run-jobs`, which finishes due jobs and ingests a few pages of failed deliveries. Jobs are claimed with `FOR UPDATE SKIP LOCKED` and a lease, so two runners never take the same one.

`tms.py` limits requests through a shared PostgreSQL budget: 30 a minute for each key, with 5 kept free for customer turns. One call to the `tms_reserve` function claims a slot.

Sync saves each page and its checkpoint together, with one statement for each table. A visit stops between pages when its time is up, and the next one continues.

## Data model

```mermaid
erDiagram
  TENANT ||--o{ MEMBERSHIP : "staff access"
  USER ||--o{ MEMBERSHIP : has
  TENANT ||--o{ BRAND : owns
  BRAND |o--o{ SHIPMENT : "sells"
  SHIPMENT ||--o{ NDR_EVENT : "failed delivery"
  NDR_EVENT ||--o| CONVERSATION : opens
  CONVERSATION ||--o{ MESSAGE : holds
  CONVERSATION ||--o{ PROPOSAL : "one per revision"
  PROPOSAL ||--o| TMS_OPERATION : "confirmed change"
  CONVERSATION ||--o{ OUTCOME : "ends in"
  SHIPMENT ||--o{ TIMELINE_EVENT : "history"
  TENANT ||--o{ JOB : queues
  TENANT ||--o{ OPT_OUT : records
```

| Table | Rule that matters |
| --- | --- |
| `ndr_events` | Unique for each tenant and Dellivery event, so reading a page again adds nothing |
| `conversations` | One for each failed delivery. Holds the state, the owner (AI or person) and the revision. |
| `proposals` | The exact offer, tied to one revision |
| `tms_operations` | At most one for each proposal, with a unique idempotency key |
| `timeline_events` | The history shown for each AWB |
| `jobs` | Unique key for each tenant, a due time and a lease |
| `opt_outs` | Checked before every contact and every write |

Voice calls, evaluator sessions, guest workspaces and sync checkpoints have their own tables in `models.py` and `backend/migrations`.

## Data and access

- Every business row has a tenant ID, and staff access is checked through membership.
- A customer link holds an expiring token. Only its hash is stored.
- An evaluator's courier key is encrypted. Each evaluation has its own workspace.
- Customer names and phone numbers from Dellivery are dropped on arrival. Only the preferred language is kept.
- Customer messages are stored as decisions, not words. The guest demo and approved Telegram tests keep the words.

## Guest demo

A guest gets a real tenant with the role `guest` and a row in `demo_workspaces`. The same recovery engine runs, but `demo_courier.py` replaces the network layer of the courier client. It can lose an answer after saving a change, which is how the demo shows reconciliation. [Demo security](docs/DEMO_SECURITY.md) lists the limits.

## Site and read models

- `frontend/src/pages` loads each page on demand. `lib/api.ts` shares, cancels and refreshes reads.
- `insights.py` builds the metrics, activity, inbox and shipment journey from saved events. It writes nothing.
- Metrics count parcels by the day the delivery failed, in IST. "Rescued" means a verified change other than a return.
- `system_status.py` reports what was last observed. Configured is never shown as healthy.
- The evaluation lab reads `app/evidence/evaluation.json`, built from saved test output by `backend/scripts/build_evidence.py`. It holds totals only.

## Outbound voice

Sarvam would run the phone line and speech. Artioq makes every decision.

1. `voice_live.py` checks eligibility, reserves credit and saves the intent before `sarvam.py` sends one request.
2. During the call, the agent calls `voice_tools.py`. Each request belongs to one call.
3. Confirmed changes use the same write path. By default a spoken yes goes to a person.
4. A job reads Sarvam's record to settle status, duration and cost. An unclear call is never repeated.

`voice_calls.mode` separates `live` from `simulator`. A simulated confirmation cannot reach the courier.

## Telegram tests

`telegram_chat.py` handles approved testers on disposable sandbox parcels. It decides who may write and about which parcel, then calls `recover_turn` like the other channels. A reply is saved with its delivery record, the update is marked done, and only then is it sent, so a crash cannot repeat it. [The guide](docs/TELEGRAM_INTEGRATION.md) lists the rules.

## Lock order

Conversation, `voice_control`, job, then `voice_calls`. Async routes never await while holding a lock.

## Trade-offs

| Choice | Gained | Given up |
| --- | --- | --- |
| Rules read customer replies, not a model | Every confirmation can be explained, costs nothing and keeps personal data inside Artioq | Unusual phrasing leads to a question or a person |
| PostgreSQL is also the job queue | A job is saved with the change that caused it, and there is one service to run | Less throughput than a dedicated queue |
| Read back after every write | "Done" always means the courier's record matches | One more request against 30 a minute, and a slower reply |
| Write retries are off by default | A courier error can never cause a second attempt that nobody approved | Changes that fail once wait for a person. The [replay with faults](docs/PRODUCT_OVERHAUL_REPORT.md#replay-with-an-unreliable-courier) shows the cost. |
| Free hosting with an outside scheduler | No monthly cost | The first visit after a quiet period is slow, and sync runs about every 15 minutes |
| Messages stored as decisions, not words | Less personal data to protect | An operator cannot read the customer's exact words later |
