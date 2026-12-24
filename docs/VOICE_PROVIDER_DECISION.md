# Phase 7 voice provider decision

## Current decision, 24 December 2026

The owner selected **Sarvam Voice Agents (Samvaad)** with numbers rented through Sarvam's own Vobiz telephony. It needs no separate carrier, offers Individual KYC, and documents outbound calling, mid-call HTTPS tools and authenticated status reads. See [the verified contract](SARVAM_INTEGRATION.md). No account entitlement, number or live call is verified yet.

Everything below is historical and superseded. DotVoice, Exotel, Plivo and the other candidates are no longer being pursued.

## Prior investigation

The prior Exotel selection is historical. The current India-only selection is below.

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

## Current selection — India-only student trial

**Primary candidate is DotVoice. Backup is Exotel.** This is a provider
selection for account verification. No candidate is verified against every
zero-budget and account-specific requirement. No live provider is enabled.

VERIFIED means an official source or inspected public form establishes the
stated feature. It does not certify an account or call. UNVERIFIED means
insufficient public evidence. UNSUPPORTED denotes a documented restriction
for the proposed route. ACCOUNT VERIFICATION REQUIRED applies to an
entitlement, balance, billing rule or requirement that must be checked in
the user's account. No international provider is under active consideration.

### Commercial and onboarding comparison

| Provider | Advertised allowance and expiry | India trial and identity | Payment, number and actual minutes |
| --- | --- | --- | --- |
| DotVoice | VERIFIED as advertised offers. Homepage lists 100 minutes. Pricing lists ₹500 signup credit. Combination and expiry UNVERIFIED. | VERIFIED public signup with optional company name, no card and an India voice product. Individual PSTN activation, KYC documents and verified destination policy ACCOUNT VERIFICATION REQUIRED. Portal notices mention PAN, GSTIN and Aadhaar where applicable. | ₹0 entry advertised. Public India outbound ₹0.90/min billed in 60-second increments. Fixed Indian DID listed at ₹150/month with free setup on that listed product. Trial caller availability, whether rental/setup/streaming can draw from credit, automatic top-up defaults and usable outbound minutes ACCOUNT VERIFICATION REQUIRED. |
| Exotel | VERIFIED 1,000 credits and 15-day trial in the current guide. | VERIFIED pre-KYC outbound tests between verified users in the same trial. Registration asks for a company name. Acceptance of a student without a legal entity and applet access ACCOUNT VERIFICATION REQUIRED. | Trial guide describes first payment as the upgrade step and trial number assignment with daily credit debits. Card deposit, usage tariff, trial streaming price and usable outbound minutes ACCOUNT VERIFICATION REQUIRED. |
| Plivo India | General trial credits documented. Exact ₹1,000 Indian allowance, usable minutes and expiry UNVERIFIED. | VERIFIED domestic India traffic requires a registered Indian business and verified onboarding. That domestic route is UNSUPPORTED for the current unregistered student. | Developer audio-streaming guide requires a voice-enabled number and says to purchase it. A zero-upfront Indian trial, any rental and card terms UNVERIFIED. |
| Vyora AI | VERIFIED ₹0 plan with 50 signup credits, 15 credits per connected minute, about three minutes. Free-credit expiry UNVERIFIED. | VERIFIED Indian outbound offering and free shared number. Student eligibility, personal KYC and verified destination rules ACCOUNT VERIFICATION REQUIRED. | Free plan advertises no credit card and a shared number. Free use through January depends on remaining credits and account terms. |
| Cora Call | VERIFIED as advertised trial of 10 free AI minutes and ₹100 signup credit. Public offer lists a WhatsApp test line. Expiry UNVERIFIED. | An Indian PSTN test caller, personal KYC, company requirements and approved +91 destination eligibility ACCOUNT VERIFICATION REQUIRED. WhatsApp trial is insufficient evidence for PSTN. | Advertises ₹0 trial. Paid PAYG lists ₹1,500/month per channel, ₹500/month per number and ₹6/min AI calling. Card terms and whether any trial minutes cover PSTN UNVERIFIED. |
| Edesy AI | VERIFIED Voice Agent offer of ₹50 signup credit without a card and a shared trial number active for 7 days. Credit expiry and free PSTN minutes ACCOUNT VERIFICATION REQUIRED. | VERIFIED documentation for Indian programmable voice. The separate Voice API guide requires KYC and purchase of a number. Student eligibility on the shared Voice Agent trial ACCOUNT VERIFICATION REQUIRED. | Voice Agent advertises ₹6/min PAYG plus telephony, and BYOK from ₹1/min plus AI and telephony. The shared trial number does not establish free access to the separate programmable API. Number rental on the required route and actual free minutes UNVERIFIED. |

### Technical comparison

| Provider | API and lifecycle evidence | Media, intelligence and Artioq fit |
| --- | --- | --- |
| DotVoice | VERIFIED public REST calling, SIP, API key and webhook features are advertised. Public Documentation and API Reference links on reviewed pages were placeholders. Call schema, authenticated event contract, usage API and hard duration limit UNVERIFIED. | Portal advertises two-way audio streaming and pricing lists WebSockets. Framing, codec, media authentication, custom LLM protocol and Gnani compatibility UNVERIFIED until account docs are available. Option A is the preferred design if confirmed. |
| Exotel | VERIFIED Basic-auth call API and authenticated Call Details retrieval. Voice status callbacks are documented. Signing of the ordinary Voice callback UNVERIFIED. Call detail lookup is the authoritative path. | VERIFIED Voicebot bidirectional WebSocket, authenticated media option and base64 PCM. Documented 8 kHz mono signed PCM is compatible with Gnani STT and TTS. Support for the needed features within a trial ACCOUNT VERIFICATION REQUIRED. |
| Plivo India | VERIFIED programmable calling and voice streaming. The unregistered-student domestic restriction takes precedence. | VERIFIED custom STT/LLM/TTS media pipeline via WebSocket. India trial codec/streaming entitlement, callback configuration and account-level limits remain unverified for this project. |
| Vyora AI | VERIFIED free-plan API rate limits, X-API-KEY and HMAC-signed post-call results. | Hindi and Tamil voices are documented. Full mid-call external recovery control, custom LLM transport, audio codec, Hinglish switching and Gnani integration UNVERIFIED. A post-call webhook alone cannot drive recovery. |
| Cora Call | Official product page describes REST and signed webhooks. Call request/event schema, signing details, hard duration and usage interfaces UNVERIFIED. | Product lists BYOK options. Bidirectional media protocol, codecs, external turn control, Gnani compatibility and required multilingual behavior UNVERIFIED. |
| Edesy AI | VERIFIED separate Voice API supports call creation and lifecycle callbacks. Entitlement to use that contract with the Voice Agent trial or a free shared caller UNVERIFIED. | VERIFIED Voice API WebSocket and text relay features. BYOK pricing is published on Voice Agent. A free account that combines caller, authenticated media, Gnani and Artioq remains unverified. |

For capabilities without evidence above, including unquoted per-account codec
options, automatic charging controls, call caps and expiry, use UNVERIFIED.
Gnani plus Artioq can supply Hindi, Tamil, Hinglish and English if the carrier
allows the documented media formats. The managed alternatives must demonstrate
the corresponding speech and live turn integration independently.

### Recommendation and January 31 readiness

DotVoice ranks first because its inspected signup makes company name optional
and advertises no card, while the product advertises an India-native media path.
Exotel ranks second because its test and PCM contracts are more detailed, but
the registration and trial Voicebot entitlement require confirmation. Vyora
has stronger public free shared-number and signed-result evidence than the
other managed alternatives, with no verified live orchestrator contract.
No numerical score is assigned to unknown account capabilities.

DotVoice signup advertises minutes of setup. KYC and activation turnaround
are unverified. Exotel's documented 15-day window cannot cover a December 24
start through January 31. Start it only if selected and during a period
that covers the actual demo, subject to terms. Edesy's seven-day trial number
has the same limitation. DotVoice, Vyora, Cora and Plivo have no verified
account allowance that can be guaranteed through January 31. Setup estimates
past registration are account-dependent for all of them.

### DotVoice handoff

1. Use the [DotVoice portal](https://dotvoice.in/login/) and select Sign Up.
   Use your own name and +91 number and leave optional company name blank.
   Complete the provider's verification yourself. If the portal requires
   business documents or payment before the first test, stop and report it.
2. After signup, check the wallet or credits area for the posted allowance,
   expiry, applicable India outbound rate, and charges for the caller,
   WebSocket streaming and number activation. Keep automatic top-ups off.
3. Look for an assigned trial caller and a verified/approved destinations
   control. Exact authenticated dashboard paths are UNVERIFIED. Do not rent
   or provision a paid DID. Use only an approved recipient and keep the number
   out of screenshots.
4. Locate the API key and account API reference. Obtain the call create and
   status lookup contract, codec and WebSocket examples, webhook settings
   and signing documentation, and duration/usage controls. Share redacted
   views of the wallet, eligibility/identity requirements, trial caller
   availability, and API/media/webhook capabilities. Do not share keys or OTPs.
5. Proposed Artioq server-side names are `DOTVOICE_API_KEY`,
   `DOTVOICE_API_BASE_URL`, `DOTVOICE_FROM_NUMBER`,
   `DOTVOICE_TEST_DESTINATION`, `DOTVOICE_WEBHOOK_SECRET` if supported,
   `DOTVOICE_MEDIA_AUTH_SECRET` if required, and `GNANI_API_KEY`.
   Keep the existing NVIDIA settings. These are proposed names, not loaded
   settings. Provider values and any additional account ID will be confirmed
   from the actual contract before implementation.

Only when the selected account proves eligibility and costs, implement
one adapter against its documented call creation and status lookup on a
mock transport. Add authenticated media and lifecycle processing and route
final transcripts through Artioq. Keep the durable courier authorization
ledger as the sole TMS write path. If DotVoice does not qualify, the backup
entry point is [Exotel registration](https://my.exotel.com/auth/register).
No registration, payment, number provisioning, credit consumption or call
was performed in this investigation.

### Sources for this decision

- [DotVoice product](https://www.dotvoice.in/), [pricing](https://www.dotvoice.in/pricing.html), [registration and portal terms](https://dotvoice.in/login/)
- [Exotel trial](https://docs.exotel.com/business-phone-system/create-a-trial-account), [signup](https://docs.exotel.com/business-phone-system/signup), [Flow API](https://docs.exotel.com/voice-apis/connect-voice-ai-with-flow-api), [Voicebot](https://docs.exotel.com/exotel-agentstream/voicebot-applet), [Call Details](https://docs.exotel.com/voice-apis/call-api-to-get-details-of-a-call)
- [Plivo India requirements](https://old-support.plivo.com/hc/en-us/articles/45875255505305-Requirements-for-Sending-SMS-and-Calls-to-India), [trial credits](https://docs.plivo.com/docs/messaging/quickstart/go-quickstart), [audio streaming](https://www.plivo.com/docs/voice-agents/audio-streaming/overview)
- [Vyora product](https://www.vyora.ai/), [plan comparison](https://www.vyora.ai/help/credits-billing/plans-compared), [API and webhook signing](https://www.vyora.ai/help/integrations/api-key-webhooks)
- [Cora Call pricing](https://coracall.com/), [developer claims](https://coracall.com/demo), [terms](https://coracall.com/terms-and-conditions/)
- [Edesy Voice Agent billing](https://edesy.in/docs/voice-agent/billing), [trial numbers](https://www.edesy.in/docs/voice-agent/phone-numbers), [Voice API](https://www.edesy.in/docs/voice-api), [developer pricing](https://edesy.in/ai-voice-agent/developers)

## Signed-in DotVoice eligibility check

The signed-in KYC page explicitly states that individual/personal accounts
are ineligible and that service requires a registered business. The account
showed KYC Not Started and a ₹20.00 wallet balance. The separate wallet
route requested API-key sign-in, so allowance details and expiry were not
verified. The public signup's optional company field does not establish
service eligibility. DotVoice is ineligible for the owner's current
unregistered-student status. Exotel is the next account-verification candidate.
No KYC submission, key disclosure, purchase or call took place.
