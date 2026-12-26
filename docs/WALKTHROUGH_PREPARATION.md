# Walkthrough preparation

The walkthrough is 20 minutes and half of the round's marks. Practise it on the hosted site after the deploy.

## Before it starts

- Open the site five minutes early, since a sleeping service takes about a minute to wake.
- Sign in to the console and open Integration health.
- Prepare a new disposable sandbox shipment. Hide keys, tokens and phone numbers.
- Have a local run ready in case the network fails.

## Running order

| Minutes | Show | Say |
| --- | --- | --- |
| 0 to 2 | [Discovery note](discovery.md) | A failed cash delivery costs ₹150 to ₹200. A desk of 40 reaches 35% of customers. |
| 2 to 7 | Chat: "Can you come tomorrow after 5?", then "yes, but Saturday", then "yes" | The first yes had a change in it, so nothing was sent. Only a clear yes to the latest offer counts. |
| 7 to 9 | Shipment timeline | Artioq saved its intent, sent one update, then read the courier's record. |
| 9 to 11 | Address with a wrong PIN, then Hindi or Tamil | It checks that the PIN is served and changes only what the customer gave. |
| 11 to 13 | STOP, then "tomorrow morning" | Contact ends, Dellivery is told, and later messages change nothing. |
| 13 to 15 | Console metrics, filters and takeover | Rescued means verified by the courier. A return is not a rescue. |
| 15 to 18 | `recovery.py`, `tms_writes.py`, the test report | How duplicates, lost replies and simultaneous channels are handled. |
| 18 to 20 | Limits and next steps | See below. |

## Likely questions

**Why not let a model run the conversation?** A wrong courier update costs money. Rules make every confirmation explainable, cost nothing and keep personal data in Artioq. The cost is less flexibility with unusual phrasing, so unclear replies lead to a question or a person.

**The replay scores 300 out of 300. Is that realistic?** No. The rules were developed with that sample in view, and its courier is simulated. That is why there is a second set of phrases not taken from the sample. The first run of that set exposed 22 failures, which led to fixes. A fair estimate needs new customer messages.

**What if the courier's reply is lost?** The intent is already saved. Artioq reads the shipment. If the change is there, it is recorded. If not, a person reviews it.

**What if a customer confirms in chat and on a call together?** Both take the same database lock and check the offer's revision. A test runs them at once and sees one write.

**Why PostgreSQL for jobs?** The job is saved with the change that caused it, and no extra service is needed at this scale.

**What would break first at ten times the volume?** The courier's 30 requests a minute, then the free server. Prioritise recent failures, then ask Dellivery for webhooks and a higher limit.

**Did you make a real call?** Answer from [the live record](VOICE_LIVE_VERIFICATION.md). As of 25 December 2026, no.

## Role-play: a wrong reschedule

The head of operations asks why a parcel was moved to a slot the customer did not want.

1. **Own it first.** "The customer got the wrong slot. I am sorry. Here is what happened and what we are doing for them now."
2. **Fix the parcel.** Take over the conversation, ask the customer for the right slot and confirm it. The courier's record is read again before anyone says it is done.
3. **Show the record.** Open the AWB timeline: the offer shown, the customer's yes, the change sent and the courier's answer. This separates a misread reply, a customer who changed their mind, and a courier change.
4. **Say how far it goes.** Count other cases with the same wording. If the rule is at fault, turn that action off for the brand in Brand policies while it is fixed.
5. **Prevent it.** Add the phrase as a test, fix the rule, replay the 300 conversations, then release.

Do not promise that it can never happen again. Say that a change needs a yes to an exact offer, and that a wrong one can be traced and corrected.

## Scoping trade-offs

| Chosen | Left out | Why |
| --- | --- | --- |
| Web chat and the evaluator API | Real SMS and WhatsApp | They need a provider, templates and approval. The recovery logic is the same. |
| Rules for understanding | A model that talks freely | A wrong change costs money, and customer details stay inside Artioq |
| Voice built but turned off | A live call | Consent, cost and evidence of a spoken yes need a supervised test first |
| Person review after an unclear courier answer | Automatic resending | Safe by default. The [replay with faults](PRODUCT_OVERHAUL_REPORT.md#replay-with-an-unreliable-courier) shows what it costs. |

## Week-1 metrics

| Measure | Watch for | Act when |
| --- | --- | --- |
| Customers contacted within 30 minutes of the failure | The brief's target | Most are later than 30 minutes |
| Replies, by language and failure reason | Wording that does not work | One language is far below the others |
| Rescued %, meaning verified changes other than returns | The trend against the desk's own cases | It falls for two days |
| Wrong changes, from complaints and a daily sample of 50 | Safety | Any confirmed case. Stop that action for the brand. |
| Handed to a person, and time waiting | Load on the desk | The queue grows from day to day |
| Unverified courier changes | Courier errors | More than 5% in a day |
| STOP rate | Unwanted contact | It rises after a wording change |
| Return rate and re-attempt success | The real business result | Needs delivery outcomes, so compare at the end of the week |

The limits for acting are starting suggestions. Agree them with the operations head.

## Say plainly

- SMS and WhatsApp are simulated. Web chat is real.
- No genuine call has been made.
- Native Hindi and Tamil review is pending.
- The pilot result is a local simulation, not a field result.
