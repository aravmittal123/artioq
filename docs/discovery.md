# Discovery note

## The problem

About 18% of cash-on-delivery parcels fail on the first attempt. A 40 person desk phones customers and reaches about 35% of them. A parcel nobody rescues goes back to the seller, which costs the brand ₹150 to ₹200 in two-way freight. These figures come from the client brief and kickoff call.

## Users

| User | Need |
| --- | --- |
| Customer | Fix a failed delivery in a minute, in their own language, without repeating themselves |
| Recovery operator | See only the cases that need a person, with the full history |
| Operations manager | Know how many deliveries are rescued, how fast and at what cost |
| Seller brand | Keep its own tone, languages and allowed actions |

## Workflow

1. Dellivery records a failed delivery. Artioq reads it, with the reason and the customer's language.
2. Artioq opens a conversation suited to the reason: nobody reachable, address problem, later date, refusal or cash not ready.
3. The customer replies freely. Artioq works out the request and reads back the exact change.
4. Only a clear yes to that offer sends the change to Dellivery. Artioq reads the shipment again before saying it is done.
5. If there is no reply, one reminder follows, then a person takes over. STOP ends contact at once and is passed to Dellivery.

## Baseline and pilot targets

| Measure | Today | Target | How Artioq measures it |
| --- | --- | --- | --- |
| Customers reached | 35% | Outreach within 30 minutes of failure | Contacted conversations and their times |
| Returned to seller | 31% | Under 24% | Needs live courier outcomes |
| Successful re-attempts | Not given | Over 70% | Needs live delivery outcomes |
| Median time to resolve | Not given | Under 2 hours | First message to verified courier change |
| Cost for each rescue | Desk cost not given | Under ₹10 | Call cost divided by verified rescues |

Artioq counts a delivery as rescued only when the courier's own record shows the change. A return is resolved, not rescued.

## Scope

**Included:** new delivery slot, address correction with PIN check, switch to prepaid with a payment link, return to seller, STOP, human takeover, four languages, brand settings and an operations console.

**Excluded:** refunds, discounts, collecting payment, real SMS or WhatsApp, and calls to real customers. Messages outside web chat are simulated. Outbound calling is built but has not been used.

## Facts that shaped the design

- Dellivery allows 30 requests a minute for each key, returns 50 records a page and sometimes answers with a server error.
- New slots run from today to three days ahead, never on Sunday, in the morning, afternoon or evening.
- Many addresses are incomplete, and some PIN codes are valid but not served.
- Customers mix languages, change their minds and answer something other than the question.
- Customer details must not reach an AI provider.

## Risks

| Risk | Response |
| --- | --- |
| A wrong change reaches the courier | Exact read-back, explicit yes, a check against the current offer and an independent read |
| A reply is misunderstood | Ask again or hand over. An unclear answer never confirms. |
| The courier's answer is lost | Record the intent first, then check by reading |
| Unwanted contact | STOP recognised in four languages, checked again before every action |
| Wording sounds unnatural | Native Hindi and Tamil review is still needed |
| The pilot sample flatters the result | Test separately on phrases that are not in the sample |
