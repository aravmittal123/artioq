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

## The owner's number

The owner has bought one number. Its price, renewal date and the remaining balance have not been given to Artioq, so no call budget is calculated here.

1. Read **Credits Left** and **Renews At** in Sarvam, and enter both on the console's Voice calls page on the day of a call.
2. Set `VOICE_RENEWAL_RESERVE_PAISE` to the number's renewal price, or to 0 only if the owner decides to let the number lapse.
3. Money available for calls is the balance minus that reserve. A 60 second call reserves ₹7.80 of it. With ₹159 reserved, the recorded balance must be at least **₹166.80**. At ₹166.79 Artioq refuses the call with `renewal_reserve`.
4. With both budgets at 780 paise, one connected call uses up the allowance. The next one is refused with `total_budget` until the owner raises it.

The number renews every 30 days from the same credits, with no grace period. A number bought in late December renews in late January, before the 31 January deadline. If the owner wants to keep it, the renewal credit must still be there on that date.

The ₹200 ceiling discussed earlier is a limit, not permission to spend. Keep automatic top-ups off.
