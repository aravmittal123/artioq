# API

Base address: `https://artioq.onrender.com`. Requests and replies are JSON. The generated description at `/docs` is available only outside production.

## Evaluator

No sign-in. Uses the Dellivery sandbox key you send and changes real sandbox shipments.

| Request | Body | Reply |
| --- | --- | --- |
| `POST /api/eval/conversations` | `{"awb": "…", "tms_api_key": "…"}` | `{"conversation_id": "…", "messages": [{"text": "…"}]}` |
| `POST /api/eval/conversations/{id}/messages` | `{"text": "…"}`, up to 2,000 characters | `{"messages": [{"text": "…"}]}` |

The reply to a yes comes after the courier write and a separate read. Starting again with the same AWB and key returns the same conversation.

| Code | Meaning |
| --- | --- |
| 401, 403 | Dellivery refused the key |
| 404 | No open failed delivery for this AWB, or unknown conversation |
| 409 | The customer has opted out |
| 422 | Body incomplete or malformed. Extra fields are refused. |
| 429 | More than 120 new conversations in a minute |
| 503 | Dellivery did not answer |

## Guest demo

`POST /api/v1/demo/session` with `{}` returns `access_token`. Send it as `Authorization: Bearer …`. The courier is simulated.

| Request | Use |
| --- | --- |
| `GET /api/v1/demo/scenarios` | List the ten scenarios. `automatic` marks those Artioq can play alone. |
| `POST /api/v1/demo/scenarios` | Start one: `{"scenario": "unreachable", "language": "ta"}`. Languages: `en`, `hi`, `hinglish`, `ta`. Add `"automatic": true` when the replies are the suggested ones and not a visitor's. The answer holds suggested `replies` in all four languages. |
| `GET /api/v1/demo/simulations` | Results of the automatic runs, which `/analytics`, `/queue`, `/inbox`, `/activity` and `/brands` leave out |
| `POST /api/v1/demo/conversations/{id}/messages` | Reply as the customer: `{"text": "…"}`. Optional: `message_id`, a UUID that makes a repeated send count once (`"decision": "DUPLICATE"`), and `proposal_id`, the offer on screen, so a yes to a replaced offer confirms nothing. |
| `POST /api/v1/demo/conversations/{id}/check-courier` | Settle a lost response by reading |
| `GET`, `POST /api/v1/demo/voice/calls` and `POST …/{id}/events` | Call simulator, without audio |
| `POST /api/v1/demo/reset` | Restore the workspace |

Limits are in [demo security](DEMO_SECURITY.md#limits).

## Console

Needs a token from `POST /api/v1/auth/login` or the guest session. `GET /api/v1/auth/me` lists workspaces. Paths start with `/api/v1/tenants/{tenant_id}`.

| Request | Use |
| --- | --- |
| `GET /operations/overview`, `/analytics`, `/activity` | Metrics and recent events |
| `GET /operations/queue`, `/inbox`, `/cases/{event_id}` | Queue, conversations and one shipment's full history |
| `POST /operations/conversations/{id}/messages` | Operator message |
| `POST /conversations/{id}/ownership/{action}` | Take over or return a conversation |
| `GET /operations/brands`, `POST /brands/{id}/policy` | Brand rules |
| `POST /tms/reattempts/{proposal_id}` | Send a confirmed slot. Staff only. |
| `GET /telegram`, `POST /telegram/connect`, `POST /telegram/tests` | State of the test bot, register its webhook, create a test parcel and link. The last two are for administrators. |
| `POST /web-tests` | Administrators only. Create a disposable sandbox parcel and a private web chat link: `{"reason": "ADDRESS_ISSUE", "language": "ta"}`. Ten each 10 minutes, shared with Telegram tests. |
| `GET`, `POST /voice-tests` | Administrators only. Create a disposable sandbox parcel for a genuine test call, and show what still stops the call. Neither request places or schedules a call. |
| `/voice/…` | Live calling. Staff only, and turned off. |

## Customer chat

`GET /api/v1/customer/recovery/{id}` and `POST …/messages` use the expiring token in the customer's link. `message_id` and `proposal_id` work as in the guest demo. `courier` in the reply is `sandbox` or `simulated`, and `test` marks an administrator's test parcel. Only a test parcel keeps the customer's words.

## Telegram

`POST /api/v1/telegram/webhook` is for Telegram only and needs its secret header. It answers 404 while Telegram is off. See [the Telegram guide](TELEGRAM_INTEGRATION.md).

## System

| Request | Reply |
| --- | --- |
| `GET /health`, `/health/ready` | Process, then process and database |
| `GET /api/v1/system/info`, `/status`, `/evidence` | Revision, last observed state of each integration, saved test totals, Telegram evidence and measured speeds |
| `POST /internal/run-jobs` | Scheduler only, with its bearer token |

The courier's own API is described in [the Dellivery contract](api-contract.md).
