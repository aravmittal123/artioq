# Sarvam Voice Agents integration

Contract read from official documentation on 24 December 2026. Call creation, webhook payload, analytics and API tool pages read again on 26 December with no difference. "Documented" means Sarvam publishes it. Nothing here has been exercised against the owner's account, and no Sarvam request has been sent.

## Verified contract

| Topic | Documented behaviour | Source |
| --- | --- | --- |
| Create a call | `POST https://apps.sarvam.ai/api/outbounds/v1/orgs/{org_id}/workspaces/{workspace_id}/outbounds` with `X-API-Key`. Body: `app_config` (`app_id`, `app_version`, `connection_config`, optional `agent_variables` and `app_overrides`), `user_config.user_phone_number`, optional `webhook_config` (`url`, `metadata`). `app_version` is an integer. Returns `attempt_id`. | [Create outbound call](https://docs.sarvam.ai/api-reference/instant-outbound/create) |
| Status and duration | `GET https://apps.sarvam.ai/api/analytics/v1/{org}/{workspace}/{app}/attempts`, cached for 60 seconds. Filters include `attempt_id` and `initial_agent_variables.<key>`. Returns `connectivity_status`, `duration_in_seconds`, `end_datetime` and an unmasked phone number. | [Analytics](https://docs.sarvam.ai/voice-agents/api/analytics/overview) |
| Outcome webhook | One POST after each attempt, with status `connected`, `no_answer`, `busy` or `failed`. The transcript in it is English text only. | [Webhook payload](https://docs.sarvam.ai/api-reference/instant-outbound/webhook-payload) |
| Webhook signature | HMAC-SHA256 exists only for a stored webhook referenced by `webhook_id`. The instant outbound schema accepts only `url`, so these deliveries are **unsigned**. | [Webhook configs](https://docs.sarvam.ai/api-reference/webhook-configs/overview) |
| Mid-call tools | HTTPS API tools with none, bearer, API key or basic authentication, up to 30 seconds. The documentation lists Call Transcript, Interaction ID and Call Length as insertable. The owner's dashboard offers Interaction ID but **no Call Transcript**. | [API tool](https://docs.sarvam.ai/voice-agents/build/tools/https-tool) |
| Languages | Hindi, Tamil and English, with code-mixed speech. Hinglish is not a separate language setting, so Artioq starts it as Hindi. | [Pricing FAQ](https://docs.sarvam.ai/voice-agents/pricing) |
| Limits | Pay as you go: 4 concurrent calls and 20 starts a minute. A call past a limit is rejected. | [Pricing](https://docs.sarvam.ai/voice-agents/pricing) |
| Credits | One organisation balance is shared by every product, including Voice Agents. Credits do not expire and are not topped up automatically. | [Billing](https://docs.sarvam.ai/api/platform/billing) |
| KYC | The number rental form offers Individual or Corporate. KYC must be approved before renting. | [Rent a number](https://docs.sarvam.ai/voice-agents/deploy/telephony/rent-from-sarvam) |

## Compared with the dashboard's own request

On 26 December 2026 the owner shared the cURL request that the Sarvam dashboard generates for the agent. It was read, not sent. Its identifiers are private and are kept out of this repository.

| Part | Dashboard | Artioq |
| --- | --- | --- |
| Method, URL, headers, nesting | `POST …/outbounds`, `X-API-Key`, JSON | Same |
| Organisation, workspace, agent, version, connection, agent number | Literal values | `SARVAM_*` settings, nothing hardcoded |
| `app_type` | `agent` | Same. It was left to the documented default before. |
| `artioq_call_ref`, `artioq_session` | Placeholders | New values for each call |
| `call_summary`, `user_name` | Placeholders | Not sent. `agent_variables` is optional, and Artioq does not give Sarvam a customer name. |
| `initial_bot_message`, `initial_state_name` | Placeholders | Not sent. Both are optional, and the saved greeting is used. |
| `initial_language_name` | Not shown | Sent. It is in the documented schema. |
| `webhook_config.metadata` | Example `lead_id` | `artioq_call_ref` and a one-call token |

The request says nothing about the four tools. They are part of the committed agent. `test_environment_settings_build_the_request_the_dashboard_generates` keeps this structure fixed.

## Not documented, so not assumed

- An idempotency key for call creation. Artioq sends each creation once.
- Cancelling or hanging up an instant outbound call. Artioq reports this as unsupported and disables business actions instead.
- Ringing, answered or barge-in events. Artioq records `active` only when an authenticated tool request arrives.
- A balance or per-call billing API. The operator records the balance, and cost is derived from provider duration.
- A way to send the platform transcript to a tool. See "Confirmation evidence".
- The minimum recharge amount, and when the promotional number price ends.

## How it works

1. An administrator schedules a call to an approved test phone. The worker rechecks every rule, reserves the maximum cost and saves the intent before contacting Sarvam.
2. The request carries `artioq_call_ref` and a one-call `artioq_session` token as agent variables.
3. Sarvam's agent calls the Artioq tools below. Artioq's existing recovery engine decides every reply. The courier is updated only through the existing operation ledger.
4. A webhook only prompts Artioq to read the attempt through the authenticated API, which settles status, duration and cost.
5. If a creation response is lost, Artioq searches by `artioq_call_ref`. If nothing is found after six checks, the call waits for a person and keeps its reservation. It is never dialled again automatically.

## Configure the Sarvam agent

Follow [the account setup guide](SARVAM_ACCOUNT_SETUP.md). The text to paste is in [`artifacts/sarvam`](../artifacts/sarvam), and a test keeps the tool files matched to the real endpoints.

Each reply contains `say`, `end_call` and `state`. A customer's STOP is also passed to Dellivery's opt-out endpoint, once.

## Confirmation evidence

A courier update needs proof that the customer accepted the offer Artioq returned. The tool's `utterance` comes from a language model, so it is never proof. The platform transcript could be, but the dashboard offers no variable for it.

- `VOICE_CONFIRMATION_EVIDENCE=review` (default): a spoken yes ends the call and sends the episode to a person. Nothing is written to the courier.
- `transcript`: accepted only when the platform sends role-labelled original-language turns and the agent spoke after the offer and before the customer's yes. Anything else still goes to a person.

**Without a transcript, both settings behave like `review`.** Offers, corrections, STOP and handover all work, but a spoken yes always goes to a person and Artioq never updates the courier from a call. Keep `review`. The stored conversation cannot replace the transcript, because its record of a call comes from the same agent-written `utterance`.

The tools therefore send no `transcript`. The field stays optional in the API. An opt-out is accepted through `end_contact` or `customer_turn` at any moment, including before `begin_call`. Requests without a transcript are numbered within the call: a repeat of the latest request is treated as a retry, and the same words later in the call are a new turn.

## Transcript API

Sarvam documents an authenticated transcript read, `GET https://apps.sarvam.ai/api/analytics/v1/{org}/{workspace}/{app}/transcripts/{interaction_id}`. It returns the role, original-language text and language of each turn. Artioq does not call it yet. It is the remaining route to courier updates from a call: read the transcript after the call, check the yes, then write. That is not built, and it needs a real call to verify the format.

See [credit management](VOICE_CREDIT_MANAGEMENT.md), [security](VOICE_SECURITY.md) and [the live verification plan](VOICE_LIVE_VERIFICATION.md).
