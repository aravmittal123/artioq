# Judge guide

There are three ways to evaluate Artioq. The first needs nothing from you.

| Way | What is real | Cost and access |
| --- | --- | --- |
| **1. Instant web chat** | The recovery engine, database, timeline and console. The courier and data are simulated. | Free. No account or key. |
| **2. Telegram test** | The Telegram chat, the engine and the Dellivery sandbox, on a disposable parcel | Optional. Only accounts the owner has approved. |
| **3. Evaluator API** | Everything, including the Dellivery sandbox | Your own sandbox key |

Voice calls are built but turned off. No genuine call has been made. Guests can use a simulator.

## Three-minute demo

Open <https://artioq.onrender.com>. If the server was asleep, the first page can take up to a minute. A demo reply can take about 15 seconds, because the free server is far from its database.

| Step | Do this | Look for |
| --- | --- | --- |
| 1 | **Try AI Agent** → a language → **Customer unreachable** | Artioq writes first, in that language |
| 2 | Reply in your own words, then say yes | The offer, the policy checks, "Verified by the simulated courier", and every saved step in the timeline |
| 3 | **New scenario** → **Lost courier response**. Use the suggested replies, then **Check the courier now**. | "Courier response uncertain", then verified by reading. The courier received one change. |
| 4 | **Inspect in the dashboard** | The same conversation in a private workspace with 60 other made-up parcels |
| 5 | **Take over**, write a message, then return it | Automation stops while you are in control |
| 6 | **Evaluation lab** | What is live, simulated, tested locally or not verified. The genuine Telegram test and the measured speeds, local and hosted, have their own sections. |

Also worth trying:

- **Customer demo lab** → **Play automatically**. Artioq plays both sides of seven flows, labelled as simulated. The results have their own table and count nowhere else.
- Change your mind: "tomorrow evening", then "no, make it morning". The earlier offer is cancelled.
- Write `STOP`. Contact ends and the courier is told once.
- Ask for a discount. Artioq does not promise one.
- In **Brand policies**, turn off address corrections for Nilgiri Home, then play **Wrong address**.
- **Voice recovery** runs a typed call simulation. There is no phone or audio.

**Reset chat** starts the same scenario again. **Reset** in the console restores the whole workspace. It is deleted after three hours. Please do not type real personal details.

Refreshing the page keeps the conversation. A message sent twice by a poor connection is answered once, and a yes counts only for the offer on the screen.

## Web chat on the real sandbox

An administrator can also open the web chat about a disposable Dellivery sandbox parcel, from **Integration health** → **Web chat test**. It uses the same engine and is labelled **Real Dellivery sandbox**. Guests cannot open one, and no operational number counts it.

## Telegram test

This is optional, and no other way of testing depends on it. Artioq's bot talks to an approved tester in a genuine Telegram chat about a disposable Dellivery sandbox parcel. A confirmed change is written to the sandbox and read back.

The owner approves each Telegram account and creates each parcel, because these changes reach a real sandbox. Guests cannot open a test, and an unapproved account is refused. These tests never count in operational numbers. Details are in [the Telegram page](TELEGRAM_INTEGRATION.md).

## Evaluator API

Use a disposable shipment from your own Dellivery sandbox. These requests change it.

```bash
curl -X POST https://artioq.onrender.com/api/eval/conversations \
  -H "Content-Type: application/json" \
  -d '{"awb": "<sandbox AWB>", "tms_api_key": "<sandbox key>"}'
# {"conversation_id": "…", "messages": [{"text": "…"}]}

curl -X POST https://artioq.onrender.com/api/eval/conversations/<conversation_id>/messages \
  -H "Content-Type: application/json" \
  -d '{"text": "Please deliver tomorrow evening"}'
# {"messages": [{"text": "Could you confirm delivery on … in the evening?"}]}
```

Send `{"text": "Yes"}` next. The reply comes after the courier write and a separate read, so your sandbox shipment already shows the change. A wrong key gives 401. An incomplete body gives 422.

An evaluation has its own isolated workspace. It does not appear in the guest demo or the owner's console.

## Check it yourself

| Request | Expected |
| --- | --- |
| `GET /health`, `GET /health/ready` | 200 |
| `GET /api/v1/system/info` | Running revision |
| `GET /api/v1/system/status` | Last observed state of each integration |
| `GET /api/v1/system/evidence` | The evaluation lab's numbers |

What is and is not proven is listed in [the final evidence report](FINAL_EVIDENCE_REPORT.md). Every route is on [the API page](API.md).
