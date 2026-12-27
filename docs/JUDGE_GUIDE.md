# Judge guide

There are three separate ways to test Artioq.

| Way | What is real | Cost and access |
| --- | --- | --- |
| **Guest demo** | The recovery engine, database, timeline and console. The courier and data are simulated. | Free. No account or key. |
| **Evaluator API** | Everything, including the Dellivery sandbox | Your own sandbox key |
| **Voice calls** | Nothing yet. No genuine call has been made. | Off. Paid, and needs the owner's approval. Guests can use a simulator. |

## Three-minute demo

Open <https://artioq.onrender.com>. If the server was asleep, the first page can take up to a minute. A demo reply can take about 15 seconds, because the free server is far from its database.

| Step | Do this | Look for |
| --- | --- | --- |
| 1 | **Explore live demo**, then **Continue as guest** | A private workspace with 60 made-up parcels |
| 2 | **Customer demo lab** → a language → **Customer unreachable**. Reply in your own words, then say yes. | The offer, the policy checks, and "Courier update verified" |
| 3 | Same page → **Lost courier response**. Use the suggested replies, then **Check the courier now**. | "Courier response uncertain", then verified by reading. The courier received one change. |
| 4 | **Open it in the operations console** | Every saved step in order |
| 5 | **Conversations** → **Take over**, write a message, then return it | Automation stops while you are in control |
| 6 | **Evaluation lab** | Test totals, split into real courier, simulated and local |

Also worth trying:

- **Customer demo lab** → **Play automatically**. Artioq plays both sides of seven flows, labelled as simulated. The results have their own table and count nowhere else.
- Change your mind: "tomorrow evening", then "no, make it morning". The earlier offer is cancelled.
- Write `STOP`. Contact ends and the courier is told once.
- Ask for a discount. Artioq does not promise one.
- In **Brand policies**, turn off address corrections for Nilgiri Home, then play **Wrong address**.
- **Voice recovery** runs a typed call simulation. There is no phone or audio.

**Reset** restores the workspace. It is deleted after three hours. Please do not type real personal details.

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

What is and is not proven is listed in [the final acceptance report](FINAL_ACCEPTANCE_REPORT.md). Every route is on [the API page](API.md).
