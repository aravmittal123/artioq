# Phase 7 voice provider decision

The current choice is Exotel for trial verification and Gnani Model APIs for speech.
See the alternate telephony decision below. The Agent Builder investigation
is retained as historical provider evidence.

## Initial account evidence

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

## Model APIs only — alternate telephony decision

The newer usage screenshot shows **4,999.87 Model API credits**. The API-key
scope in the screenshots is STT and TTS. The available workspace and the
owner's account access rule out using Agent Builder as the current telephony
transport. No key values were used.

| Candidate | Trial and India decision |
| --- | --- |
| Exotel | Selected for account verification. Official docs describe 15 days, 1,000 trial credits, an assigned number, and outbound testing between verified users before KYC. Voicebot trial entitlement, streaming charges, and any setup payment for this account are unverified. |
| Retell AI | Managed voice platform with bring-your-own SIP. Published platform credits alone do not establish a no-payment Indian PSTN route. |
| Vapi | Free Vapi-hosted numbers are US inbound only. Outbound needs a supported number import or SIP trunk. |
| Telnyx | Verification and account tiers determine international voice eligibility. An India-capable no-upfront-payment trial route was not verified. |
| Twilio | The Voice trial restricts recipients and destinations. Twilio blocks outbound origination from +91 caller IDs. An India route meeting this account's trial and payment constraints was not verified. |
| Plivo | Supports bidirectional STT/LLM/TTS audio streaming and trial credits. Domestic India voice requires account/business verification. A no-payment, India-enabled trial media route was not verified. |

### Selected design

Use Exotel with an assigned test caller and approved recipient. The Connect
Voice AI with Flow API can send the call through a Voicebot applet to Artioq.
Artioq will bridge the documented 8 kHz mono signed 16-bit little-endian
PCM format, decoded from Exotel's base64 media payload, into Prisma's
1,024-byte raw PCM frames with the matching sample-rate header. At 8 kHz
each Gnani STT frame represents 64 ms. Timbre can return raw PCM at 8 kHz
for the return path. Gnani also offers other containers, including WAV,
MP3, OGG Opus, mu-law and A-law. A telephony codec is chosen from the
carrier's contract. No encoded phone audio is sent as though it were PCM.

Use the existing Artioq recovery service for conversation state,
confirmation, STOP and all shipment authorization. NVIDIA remains the
existing privacy-safe advisory path. Neither provider receives TMS
credentials. Prisma v3.0 documents mixed-language STT. Hindi and Tamil
are supported by the speech APIs. Hinglish TTS is explicitly available
with Timbre v2.5 and Poorvi.

The Voicebot WebSocket supports Basic authentication. Exotel's call detail
GET uses account API credentials with the call SID, and provides an
authenticated authority for status reconciliation. The standard Voice
StatusCallback documents answered and terminal notifications. Signing on
this specific callback was not verified. Keep callbacks as untrusted
notifications unless Exotel documents authentication for this account.
A callback must never independently authorize a shipment change or
settle billing. Verify status through call detail lookup. Conversation
Intelligence webhook signing applies to a separate product.

### Credentials, costs and account checks

Account setup needs the Exotel account SID, region, API key and token,
trial caller, verified test destination, Voicebot flow ID and authenticated
media endpoint. Use separate inbound media credentials and the scoped
Gnani STT/TTS key. Keep all key material in a secret store. Confirm the
calling product is available for the trial and the active trial balance
covers the assigned number, test call, and two-way streaming before
requesting approval for any metered test.

Gnani publishes INR 20 per audio hour for STT and INR 18 per 10,000 TTS
characters, before GST. One minute of streamed recognition and 300
synthesized characters would consume approximately 0.873 credits at
those rates, excluding NVIDIA, network infrastructure and telephony.
Exotel's trial docs note rentals debit trial credits. Its public pricing
directs users to Exotel for streaming access and pricing. A complete
call estimate remains unavailable until the account's rental, call,
and streaming rates are confirmed. No live use was attempted.

### Official comparison sources

- [Exotel trial](https://docs.exotel.com/business-phone-system/create-a-trial-account)
- [Exotel Connect Voice AI](https://docs.exotel.com/voice-apis/connect-voice-ai-with-flow-api)
- [Exotel Voicebot media and authentication](https://docs.exotel.com/exotel-agentstream/voicebot-applet)
- [Exotel authenticated Call Details](https://docs.exotel.com/voice-apis/call-api-to-get-details-of-a-call)
- [Exotel streaming pricing inquiry](https://exotel.com/pricing/business-phone-system/)
- [Retell SIP](https://docs.retellai.com/general/introduction) and [pricing](https://www.retellai.com/pricing)
- [Vapi trial numbers](https://docs.vapi.ai/free-telephony) and [SIP](https://docs.vapi.ai/advanced/sip/)
- [Telnyx account tiers](https://support.telnyx.com/en/articles/1130595-account-verification)
- [Twilio Voice trial](https://www.twilio.com/docs/usage/trials/try-out-voice) and [India caller ID restrictions](https://help.twilio.com/articles/57566259695003)
- [Plivo audio streaming](https://www.plivo.com/docs/voice-agents/audio-streaming/overview) and [India requirements](https://old-support.plivo.com/hc/en-us/articles/45875255505305-Requirements-for-Sending-SMS-and-Calls-to-India)
- [Gnani STT WebSocket](https://docs.gnani.ai/api/STT/stt-websocket), [TTS WebSocket](https://docs.gnani.ai/api/TTS/tts-websocket), [billing](https://docs.gnani.ai/resources/limits-and-billing), and [languages](https://docs.gnani.ai/resources/indian-languages)
