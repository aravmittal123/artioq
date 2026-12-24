# Sarvam Voice Agents integration

Contract read from official documentation on 24 December 2026. "Documented" means Sarvam publishes it. Nothing here has been exercised against the owner's account, and no Sarvam request has been sent.

## Verified contract

| Topic | Documented behaviour | Source |
| --- | --- | --- |
| Create a call | `POST https://apps.sarvam.ai/api/outbounds/v1/orgs/{org_id}/workspaces/{workspace_id}/outbounds` with `X-API-Key`. Body: `app_config` (`app_id`, `app_version`, `connection_config`, optional `agent_variables` and `app_overrides`), `user_config.user_phone_number`, optional `webhook_config` (`url`, `metadata`). Returns `attempt_id`. | [Create outbound call](https://docs.sarvam.ai/api-reference/instant-outbound/create) |
| Status and duration | `GET https://apps.sarvam.ai/api/analytics/v1/{org}/{workspace}/{app}/attempts`, cached for 60 seconds. Filters include `attempt_id` and `initial_agent_variables.<key>`. Returns `connectivity_status`, `duration_in_seconds`, `end_datetime` and an unmasked phone number. | [Analytics](https://docs.sarvam.ai/voice-agents/api/analytics/overview) |
| Outcome webhook | One POST after each attempt, with status `connected`, `no_answer`, `busy` or `failed`. The transcript in it is English text only. | [Webhook payload](https://docs.sarvam.ai/api-reference/instant-outbound/webhook-payload) |
| Webhook signature | HMAC-SHA256 exists only for a stored webhook referenced by `webhook_id`. The instant outbound schema accepts only `url`, so these deliveries are **unsigned**. | [Webhook configs](https://docs.sarvam.ai/api-reference/webhook-configs/overview) |
| Mid-call tools | HTTPS API tools with none, bearer, API key or basic authentication, up to 30 seconds. The platform can insert Call Transcript, Interaction ID and Call Length. | [API tool](https://docs.sarvam.ai/voice-agents/build/tools/https-tool) |
| Languages | Hindi, Tamil and English, with code-mixed speech. Hinglish is not a separate language setting, so Artioq starts it as Hindi. | [Pricing FAQ](https://docs.sarvam.ai/voice-agents/pricing) |
| Limits | Pay as you go: 4 concurrent calls and 20 starts a minute. A call past a limit is rejected. | [Pricing](https://docs.sarvam.ai/voice-agents/pricing) |
| Credits | One organisation balance is shared by every product, including Voice Agents. Credits do not expire and are not topped up automatically. | [Billing](https://docs.sarvam.ai/api/platform/billing) |
| KYC | The number rental form offers Individual or Corporate. KYC must be approved before renting. | [Rent a number](https://docs.sarvam.ai/voice-agents/deploy/telephony/rent-from-sarvam) |

## Not documented, so not assumed

- An idempotency key for call creation. Artioq sends each creation once.
- Cancelling or hanging up an instant outbound call. Artioq reports this as unsupported and disables business actions instead.
- Ringing, answered or barge-in events. Artioq records `active` only when an authenticated tool request arrives.
- A balance or per-call billing API. The operator records the balance, and cost is derived from provider duration.
- The exact format of the Call Transcript variable. See "Confirmation evidence".
- The minimum recharge amount, and when the promotional number price ends.

## How it works

1. An administrator schedules a call to an approved test phone. The worker rechecks every rule, reserves the maximum cost and saves the intent before contacting Sarvam.
2. The request carries `artioq_call_ref` and a one-call `artioq_session` token as agent variables.
3. Sarvam's agent calls the Artioq tools below. Artioq's existing recovery engine decides every reply. The courier is updated only through the existing operation ledger.
4. A webhook only prompts Artioq to read the attempt through the authenticated API, which settles status, duration and cost.
5. If a creation response is lost, Artioq searches by `artioq_call_ref`. If nothing is found after six checks, the call waits for a person and keeps its reservation. It is never dialled again automatically.

## Configure the Sarvam agent

In the agent's **Settings**, set **Max call length** to 1 minute, matching `VOICE_MAX_CALL_SECONDS`, turn **Voicemail** off, and allow English, Hindi and Tamil.

In **Variables**, add inputs `artioq_call_ref` and `artioq_session` with empty defaults, and turn off sending both to the LLM.

In **Settings → Secrets**, store the value of `SARVAM_TOOL_AUTH_SECRET`. Create four POST API tools with bearer authentication using that secret and a 30 second wait. Every JSON body contains:

- `session`: `@artioq_session`
- `interaction_id`: `@Interaction ID`
- `transcript`: `@Call Transcript`

| Tool | URL on `PUBLIC_BASE_URL` | Extra field |
| --- | --- | --- |
| `begin_call` | `/api/v1/voice/sarvam/begin` | `answer`: `available`, `wrong_person` or `declined` |
| `customer_turn` | `/api/v1/voice/sarvam/turn` | `utterance`: the customer's exact words |
| `end_contact` | `/api/v1/voice/sarvam/signal` | `kind`: `opt_out` or `human` |
| `check_result` | `/api/v1/voice/sarvam/result` | none |

Each reply contains `say`, `end_call` and `state`. Suggested instructions:

> You are an automated delivery assistant. Say so in your first sentence and ask whether this is the right person and a good time to talk. Then call `begin_call`. Say exactly what `say` contains, in the customer's language, and ask nothing else. After every customer reply, call `customer_turn` with their exact words. Never say a delivery, address, payment or return is changed unless a tool's `state` is `verified`. If they ask not to be contacted, call `end_contact` with `opt_out`. If they ask for a person, use `human`. When `end_call` is true, say `say` and hang up. Never ask for an OTP, PIN, CVV or card number, and never promise refunds or discounts.

Commit the agent version. Only a committed version can be deployed.

## Confirmation evidence

A courier update needs proof that the customer accepted the offer Artioq returned. The tool's `utterance` comes from a language model, so it is never proof. The platform transcript could be, but its format is undocumented.

- `VOICE_CONFIRMATION_EVIDENCE=review` (default): a spoken yes ends the call and sends the episode to a person. Nothing is written to the courier.
- `transcript`: accepted only when the platform sends role-labelled original-language turns and the agent spoke after the offer and before the customer's yes. Anything else still goes to a person.

To verify the format, use **Test** on a tool in Sarvam or make the first approved call. The Artioq log line `voice_transcript_shape` reports the structure without recording any words. Switch to `transcript` only if it says `accepted` for a real conversation.

## Account setup checklist

No step has been taken on the owner's behalf. Send screenshots only with keys, phone numbers and identity numbers hidden.

1. **Settings → Billing**: check **Credits Left** and note the minimum amount that **Add credits** accepts. Do not pay yet.
2. **Deploy → Phone Numbers → Add Connection → Rent from Sarvam**: choose **Individual**, read the KYC requirements and submit them yourself.
3. After approval, check the number's price, whether free credits can pay for it, and the **Renews At** date.
4. Create the agent as above. Copy its ID from the agent's **···** menu, and note its committed version number.
5. Copy the organisation and workspace IDs from the dashboard URL or **Settings**. Copy the connection ID and rented number from **Deploy → Phone Numbers**.
6. Create a key in **Settings → API Key**. Enter it directly in the environment. Never paste it into chat.
7. Check **Deploy → Deploy with code** for the outbound call recipe. If it is available to the account, set `VOICE_ENTITLEMENT_VERIFIED=true`.
8. Add your own phone to `VOICE_TEST_ALLOWLIST`.

See [credit management](VOICE_CREDIT_MANAGEMENT.md), [security](VOICE_SECURITY.md) and [the live verification plan](VOICE_LIVE_VERIFICATION.md).
