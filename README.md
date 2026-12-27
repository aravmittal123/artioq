<p align="center"><img src="docs/brand/artioq-logo.png" alt="Artioq" width="220"></p>

# Artioq: Intelligent Delivery Recovery

Artioq turns failed cash-on-delivery parcels into second chances. It reads failed deliveries from the Dellivery TMS, talks to the customer in English, Hindi, Hinglish or Tamil, and turns the reply into one exact, confirmed change. It then reads the courier's own record before calling the change done.

**[Open the live site](https://artioq.onrender.com)** ([same site on Vercel](https://artioq.vercel.app)) · **[Judge guide](docs/JUDGE_GUIDE.md)** · **[Architecture](ARCHITECTURE.md)** · **[API](docs/API.md)** · **[Test evidence](docs/FINAL_ACCEPTANCE_REPORT.md)**

![Landing page](docs/screenshots/landing.png)

## Try it in three minutes

1. Open <https://artioq.onrender.com> and choose **Try AI Agent**. No password or key is needed. The free server can take up to a minute to wake.
2. Pick a language and a problem. Artioq writes first. Reply in your own words, then say yes.
3. Try **Lost courier response**. The courier saves the change but its answer never arrives. Artioq settles it by reading, and the courier receives one change, not two.
4. Choose **Inspect in the dashboard** to see the same parcel as an operator. Take over a chat in **Conversations**, then read the metrics in **Command center**.

Every guest gets a private workspace with made-up parcels, deleted after three hours. The recovery engine is the real one. The courier is simulated inside Artioq.

## Test logins

| Who | How |
| --- | --- |
| Judge or guest | **Try AI Agent** or **Explore live demo** on the live site. No account is needed. |
| Evaluator API | No login. Send your own Dellivery sandbox key. |
| Administrator | Not published, because this repository is public. Create one [locally](#run-it-locally). |

## The problem

About 18% of cash-on-delivery orders fail at first, and each return costs ₹150 to ₹200. These figures come from the competition brief. They are not Artioq results. Many failures can be fixed with one short exchange, but calling by hand is slow, needs several languages, and leaves no proof that the courier saved the change.

## Feature status

| Area | What works | How it was checked |
| --- | --- | --- |
| Ingestion | Reads pages of 50, saves a checkpoint with each page, ignores repeats | Real sandbox and tests |
| Conversations | English, Hindi, Hinglish and Tamil, with corrections and combined requests | Real sandbox and tests. Native speakers have not reviewed the replies. |
| Courier changes | New slot, address, prepaid link, return and opt-out, each confirmed by a separate read | Real sandbox |
| Lost responses | Settled by reading. The change is not sent again. | Simulated faults |
| Safety | Clear yes to the current offer, brand rules, STOP, no promise of refund or discount | Tests and pilot replay |
| Console | Metrics, queue, timelines, takeover, policies, integration health, evidence | Tests and browser checks |
| Outreach | First message and one reminder | Simulated. No SMS or WhatsApp provider is connected. |
| Telegram test chat | Approved testers on disposable sandbox parcels, with the same engine | Tests with stand-ins, plus one genuine recovery reported by the owner. Optional, off by default. [Guide](docs/TELEGRAM_INTEGRATION.md) |
| Brand settings | Tone, languages and allowed actions for each brand | Tests and live guest demo |
| Voice | Built for Sarvam with consent, credit limits, STOP at any moment, and a person checking every spoken yes | Tests with a stand-in and Sarvam's published contract. **No genuine call has been made.** Turned off. [Status](docs/VOICE_LIVE_VERIFICATION.md) |

## Screenshots

All data shown is synthetic.

| | |
| --- | --- |
| ![Command center](docs/screenshots/command-center-light.png) Command center | ![Lost response in the demo lab](docs/screenshots/demo-lost-response.png) Lost courier response |
| ![Tamil recovery](docs/screenshots/demo-tamil.png) Recovery in Tamil | ![Shipment journey](docs/screenshots/shipment-journey.png) Shipment journey |
| ![Conversations](docs/screenshots/conversations.png) Conversations and takeover | ![Call simulator](docs/screenshots/voice-simulator.png) Call simulator |
| ![Evaluation lab](docs/screenshots/evaluation-lab.png) Evaluation lab | ![Analytics](docs/screenshots/analytics.png) Analytics |

## How it works

```mermaid
flowchart LR
  TMS[Dellivery TMS] -->|failed deliveries| Sync[Sync and deduplicate]
  Sync --> DB[(PostgreSQL)]
  DB --> Engine[Recovery engine]
  Customer[Web chat, evaluator API, voice when enabled] <--> Engine
  Engine --> Policy[Policy and clear yes]
  Policy --> Write[Saved, sent once, read back]
  Write --> TMS
  Write --> DB
  DB --> Console[Operations console]
```

- **Rules read the request.** NVIDIA may suggest which question to ask when a reply is unclear. It sees labels only and cannot confirm or change anything.
- **A correction cancels the earlier offer**, so an old yes cannot approve a new change.
- **Writes are saved before they are sent**, carry an idempotency key, and count only after a matching read.
- **PostgreSQL is also the job queue.** There is no Redis, Kafka or separate service.

More in [ARCHITECTURE.md](ARCHITECTURE.md).

## Evidence

| Check | Result | Kind |
| --- | --- | --- |
| Automated tests | 957 passed, 0 failed, 0 skipped, 27 December | Local PostgreSQL with stand-ins |
| Conversations the code had not seen, [first run](docs/ADVERSARIAL_EVALUATION.md) | 478 of 500, 426 of 500, 58 of 80 and 28 of 40, in four languages. Fixed since. | **Simulated courier** |
| Pilot replay | 300 of 300 conversations, 152 of 152 change details | **Simulated courier** |
| Pilot replay with a courier that fails at random | 251 of 300 with write retries off, 300 of 300 with them on. No duplicate changes. | **Simulated courier** |
| Evaluator on the hosted site | 25 of 25 outcomes, every recovery flow in four languages, 26 December, revision `443f2ab`. One Tamil street kept an extra word, [now fixed](docs/FINAL_ACCEPTANCE_REPORT.md#faults-found-and-fixed). | Real Dellivery sandbox |
| Guest demo on the hosted site | 40 of 40: ten scenarios in four languages | **Simulated courier** |
| Evaluator on the hosted site, repeated | 8 of 8 on new parcels, 27 December, revision `a7b12fe` | Real Dellivery sandbox |
| Genuine Telegram recovery | One. The courier change was read back separately. The customer's yes is reported by the owner. Hindi, Hinglish and Tamil were not tried. | Telegram and real Dellivery sandbox |
| Unclear reply sent to NVIDIA on the hosted site | Real model answer in 3 of 3 | Real NVIDIA endpoint, intent labels only |
| Genuine phone call | Not run | |

The rules were developed with the pilot sample in view. Its score does not predict accuracy on hidden tests. Details are in [the final evidence report](docs/FINAL_EVIDENCE_REPORT.md), [the earlier acceptance report](docs/FINAL_ACCEPTANCE_REPORT.md) and the console's Evaluation lab.

## Evaluator API

| Step | Request |
| --- | --- |
| Start | `POST /api/eval/conversations` with `{"awb": "…", "tms_api_key": "…"}` |
| Each turn | `POST /api/eval/conversations/{id}/messages` with `{"text": "…"}` |

These use the Dellivery key you send and change real sandbox shipments. They need no sign-in and never use the simulated courier. The server must have `ENABLE_EVAL_API=true`. See the [judge guide](docs/JUDGE_GUIDE.md#evaluator-api) for a full example and the [API page](docs/API.md) for every route.

## Run it locally

You need Docker, or Python 3.12, Node 22 and PostgreSQL 16.

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Set `DATABASE_URL` and `APP_SECRET_KEY` in `.env`. The site opens at `http://localhost:8080`, and the guest demo works without any key. There are no default users. To create an administrator, set `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`, then run:

```powershell
$env:PYTHONPATH = "backend"; python backend/scripts/bootstrap.py
```

Every setting and its default is in [`.env.example`](.env.example).

## Test it

Use a new, empty local PostgreSQL database. Never use a hosted one.

```powershell
$env:ARTIOQ_POSTGRES_TESTS = "1"; $env:PYTHONPATH = "backend"; $env:DATABASE_URL = "<local URL>"
python -m alembic -c backend/alembic.ini upgrade head
python -m pytest backend/tests -q
npm --prefix frontend ci
npm --prefix frontend run build
```

## Deployment

One free Render service runs the API and the site. Vercel serves a second copy of the site and [forwards its API calls](docs/VERCEL_DEPLOYMENT.md) to Render. Neon holds the data. cron-job.org calls the job endpoint. Steps, settings and rollback are in [the production guide](docs/PRODUCTION_ENVIRONMENT.md).

## Security and privacy

- Guests are limited on the server to their own synthetic workspace. See [demo security](docs/DEMO_SECURITY.md).
- Customer names and phone numbers from Dellivery are dropped on arrival. Customer messages are stored as decisions, not words, except in the demo, approved Telegram tests and an administrator's web chat tests.
- Evaluator keys are encrypted and never logged or returned.
- Voice rules are in [voice security](docs/VOICE_SECURITY.md).

## Repository

| Path | Content |
| --- | --- |
| `backend/app` | FastAPI application, recovery engine, courier client, jobs |
| `backend/migrations`, `backend/tests`, `backend/scripts` | Schema, tests, evaluation and operations scripts |
| `frontend/src` | React site: `pages`, `ui` components, `lib`, `styles` |
| `docs` | Guides, reports and screenshots |

Built with FastAPI, SQLAlchemy, PostgreSQL, React, TypeScript and Vite. Charts and routing are written in the project. Fonts are self-hosted.

## AI usage log

The product understands customers with its own rules. AI coding assistants, including Codex and Claude Code, helped write the code, tests and documents under the owner's direction. [The log](docs/AI_USAGE.md) says what was used, for what, and how it was checked.

## Known limits

- The free server sleeps when idle, and hosted replies are slower than local ones. On 26 December an evaluator request took a median of 4.70 s, and a guest demo turn about 15 s. [The cause](docs/FINAL_ACCEPTANCE_REPORT.md#slow-replies) is distance to the database.
- `TMS_RETRY_WRITES` is off, so a courier error on a write is read back and left for a person instead of being resent.
- No SMS or WhatsApp provider is connected.
- On the hosted plan a full scan of failed deliveries takes about 3.5 hours, so a new one can wait longer than the 30 minutes in the brief.
- A rescued parcel means a verified courier change. Artioq has not observed final deliveries.

## More documents

[Discovery note](docs/discovery.md) · [Requirements and evidence](docs/COMPETITION_REQUIREMENTS_MATRIX.md) · [Design system](docs/FRONTEND_DESIGN_SYSTEM.md) · [Uptime and cost](docs/UPTIME_AND_COST_PLAN.md) · [Courier API as observed](docs/api-contract.md) · [Overhaul report](docs/PRODUCT_OVERHAUL_REPORT.md) · [Sarvam setup](docs/SARVAM_ACCOUNT_SETUP.md) · [Telegram test chat](docs/TELEGRAM_INTEGRATION.md) · [Use of AI](docs/AI_USAGE.md)
