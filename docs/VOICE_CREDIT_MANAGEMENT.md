# Voice credit management

All amounts are integer paise. One Sarvam credit is one rupee.

## Published rates, read 24 December 2026

| Item | Rate |
| --- | --- |
| Agent, pay as you go | ₹3.50 per started 60 seconds |
| Sarvam telephony | ₹0.20 per started 30 seconds |
| Number rental | ₹59 per 30 days in the [documentation](https://docs.sarvam.ai/voice-agents/pricing). The owner's dashboard calls this promotional and shows ₹159 as standard, so Artioq reserves ₹159. |
| Unanswered, busy or failed calls | Free. Voicemail counts as connected. |

A 55 second call costs ₹3.90. Prices exclude GST. The 18% rate used below is the owner's assumption, not a checked figure.

## Rules in code

- Before dispatch, Artioq reserves the maximum call length plus one minute for wrap-up: ₹7.80 for a 60 second limit.
- Reservation takes a row lock, so two workers cannot use the same credit.
- Unknown cost stays reserved in full. A call is settled only from provider duration, or by an administrator at full cost.
- New calls stop when calling is paused, the recorded balance is missing or older than 24 hours, the renewal date is missing or past, either budget is reached, or the renewal reserve would be touched.
- Calling pauses itself if Sarvam reports no credit, refuses access, or a call costs more than its reservation.
- Settled cost is derived from duration. Sarvam publishes no per-call billing API, so compare it with **Settings → Usage**.

## Can the project afford it?

| Plan | Cash including GST | Calls of 55 seconds |
| --- | ---: | ---: |
| Rent now, protect a ₹159 renewal, spend up to ₹200 | ₹200 | 12, since the last one must still fit a ₹7.80 reservation |
| Rent now, protect a ₹159 renewal, make one call | about ₹148 | 1 |
| Rent on or after 2 January 2027 and cancel before renewal | ₹0 if free credits can pay for a number | 9 from the remaining ₹41 |

The third plan works because 30 days from 2 January ends after the 31 January deadline. It needs `VOICE_RENEWAL_RESERVE_PAISE=0`, which is the owner's decision, and the number is lost afterwards. Whether free credits can rent a number is unverified. Sarvam rejects top-ups below a minimum that it does not publish.
