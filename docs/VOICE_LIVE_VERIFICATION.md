# Live voice verification plan

**Status: not started. No call has been placed and no credit used.** Each call needs the owner's explicit approval.

## Status on 26 December 2026

| Item | State | Evidence |
| --- | --- | --- |
| Endpoint, `X-API-Key` header, payload, integer agent version | Matches the documentation | `test_sarvam_contract.py`, local double |
| Four tools without a transcript, bearer secret, one-call session, interaction binding | Works | `test_voice_tools.py`, local double |
| Webhook and lost-response reconciliation, no second dial | Works | `test_voice_live.py`, local double |
| STOP at any moment, handover, spoken yes to a person | Works | `test_voice_tools.py`, local double |
| Approved handset only, ₹7.80 budgets, ₹159 reserve, guests refused | Works | `test_voice_live.py`, local double |
| Voice off on the hosted site, guest call and control requests refused | Observed on `cee3cf6` | Tools 404, guest requests 403 |
| Agent version 2, settings saved in Render, secret replaced | Reported by the owner, not seen | None |
| A real Sarvam request, call, webhook, audio or charge | **Never happened** | None |

## Before asking for approval

- [ ] KYC approved, the purchased number shown as active, outbound API available to the account.
- [ ] Revised instructions committed in Sarvam and `SARVAM_APP_VERSION` set to that version.
- [ ] Exposed tool secret replaced in Render and Sarvam.
- [ ] **Max call length** is 1 minute in Sarvam. Artioq reserves the cost of two minutes but cannot hang up.
- [ ] Recorded balance is at least ₹166.80, which is one call plus the ₹159 number reserve.
- [ ] Settings entered and the console's Voice calls page shows no blockers.
- [ ] The owner's own phone is the only entry in `VOICE_TEST_ALLOWLIST`.
- [ ] `CRON_JOB_TOKEN` rotated.
- [ ] Tested revision deployed with the owner's approval. `/api/v1/system/info` shows it.
- [ ] Jobs run at least once a minute during the test. The normal 15 minute schedule is too slow for dispatch and settlement.
- [ ] A disposable sandbox shipment with recorded outreach and reminder.
- [ ] Balance and renewal date recorded in the console on the same day, and **Allow calling** pressed there. Calling starts paused.
- [ ] The call falls between 10:00 and 18:00 IST, at least 20 minutes after the reminder.

## Approval request to send

> One English call to your approved phone (masked in the console), 60 seconds at most, costing up to ₹7.80 in credit. You will ask for a new delivery slot on a disposable sandbox shipment. With the default setting your yes is sent for review and nothing is written to Dellivery. Shall I place this one call?

A courier update from a call cannot be tested yet, because Sarvam's dashboard offers no transcript variable. See [confirmation evidence](SARVAM_INTEGRATION.md#confirmation-evidence).

## Record for each call

| Evidence | First call | Second call |
| --- | --- | --- |
| Handset rang and was answered | | |
| Automated identity stated | | |
| `voice_transcript_shape` (expect `NoneType`) | | |
| Interaction ID in the tools equals the one in Sarvam's record | | |
| Offer read back and explicit yes | | |
| Courier operation and independent Dellivery read | Not expected | |
| Provider attempt ID, duration and status | | |
| Credits left before and after | | |

If the call connects without a verified courier change, report partial verification. One English call says nothing about Hindi, Hinglish or Tamil.
