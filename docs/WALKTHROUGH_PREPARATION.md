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

## Say plainly

- SMS and WhatsApp are simulated. Web chat is real.
- No genuine call has been made.
- Native Hindi and Tamil review is pending.
- The pilot result is a local simulation, not a field result.
