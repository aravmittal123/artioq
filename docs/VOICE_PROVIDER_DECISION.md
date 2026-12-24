# Phase 7 voice provider decision

## Account evidence

The supplied personal Gnani APIs screenshots show Speech-to-Text, Text-to-Speech,
Language Model, Voice Cloning and API Keys. Billing shows 4,999 credits left,
approximately 15,000 STT minutes or 27.8 lakh TTS characters, zero credits spent
as displayed, and ₹0 in purchases. The screenshots do not show an Agent Builder
organisation, a whitelisted destination, a calling trunk, or PSTN pricing.
Model API credit expiry and PSTN eligibility are unverified.

## Documented integration paths

| Topic | Verified evidence |
| --- | --- |
| Gnani owns an outbound product | Agent Builder documents a test-call API for a whitelisted number. The example uses countryCode +91 and a separate ten-digit phone field. A successful submission is an initiation acknowledgment. |
| Gnani account entitlement | The screenshots establish the Model APIs workspace only. Access to Agent Builder, calling trunk/number, destination approval and applicable calling charges remain unverified. |
| Speech API authentication | Model requests use X-API-Key-ID at api.vachana.ai. REST and realtime WebSockets are documented. |
| Agent Builder authentication | Platform API calls use a separate authorised x-api-key and a botId. Developer test calls use environment=development. Whitelisted destinations require OTP and account-manager registration may be required. |
| External Artioq backend | Model APIs allow Artioq to supply its own logic between STT and TTS. Agent Builder documents pre-call configuration, external MCP tools and post-call webhooks. Native NVIDIA selection or a turn-by-turn external orchestrator hook in this account remains unverified. |
| Speech languages | Hindi and Tamil STT and TTS are documented. Prisma v3.0 handles mixed-language speech. Hinglish TTS is explicitly documented with Timbre v2.5, Poorvi, and hi-en. Timbre v3.0 Hinglish is marked TBC. |
| Post-call callback | Configure a reachable HTTPS POST callback, enable Agent Builder signing and store its shared secret separately. Verify X-Inya-Timestamp and X-Inya-Signature over the exact raw payload, enforce freshness, deduplicate, and retain only necessary event data. The callback is after the conversation and can include sensitive transcript and call metadata. |

In an Artioq-hosted pipeline, the architecture is telephony transport,
Gnani STT, Artioq recovery engine with its existing safe NVIDIA advisory, and
Gnani TTS. It requires a sanctioned two-way media path. Agent Builder offers
a possible managed PSTN route if the organisation and callable agent are
available. Its post-call webhook alone does not provide live conversation turns.

A separate carrier is required if the owner only has Model APIs. Exotel
documents an account-restricted trial with limited credits, a test number,
verified users and a bidirectional Voicebot WebSocket. Trial access to that
applet, India onboarding and whether all transport charges are covered still
require confirmation. Twilio is a secondary candidate. Its trial limits
destinations and Twilio prohibits outbound origination from Indian caller IDs.
No zero-charge Indian PSTN path is verified for this account.

No call, purchase, phone whitelist request, API key creation, or metered speech
request was made. Live work requires entitlement and billing evidence,
an approved test recipient, and explicit owner approval.

## Official references

- [Gnani Model APIs](https://docs.gnani.ai/api/introduction/introduction)
- [Gnani languages](https://docs.gnani.ai/resources/indian-languages)
- [Gnani Model API billing](https://docs.gnani.ai/resources/limits-and-billing)
- [Gnani Agent Builder test calls](https://docs.gnani.ai/Platform/Trigger_Call)
- [Gnani whitelisting](https://docs.gnani.ai/whitelisting-phone-numbers)
- [Agent settings and post-call callback](https://docs.gnani.ai/Platform/Update_Agent)
- [Signing and API keys](https://docs.gnani.ai/api-keys-and-webhooks)
- [External MCP integration](https://docs.gnani.ai/mcp-server-integration)
- [Gnani LLM settings](https://docs.gnani.ai/llm-settings)
- [Exotel trial](https://docs.exotel.com/business-phone-system/create-a-trial-account)
- [Exotel bidirectional Voicebot transport](https://docs.exotel.com/exotel-agentstream/voicebot-applet)
- [Twilio voice trial](https://www.twilio.com/docs/usage/trials/try-out-voice)
- [Twilio India caller ID restrictions](https://help.twilio.com/articles/57566259695003)
