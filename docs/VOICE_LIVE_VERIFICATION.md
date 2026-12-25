# Live voice verification plan

**Status: not started. No call has been placed and no credit used.** Each call needs the owner's explicit approval.

## Before asking for approval

- [ ] KYC approved, the purchased number shown as active, outbound API available to the account.
- [ ] Settings entered and the console's Voice calls page shows no blockers.
- [ ] The owner's own phone is the only entry in `VOICE_TEST_ALLOWLIST`.
- [ ] `CRON_JOB_TOKEN` rotated.
- [ ] Tested revision deployed with the owner's approval. `/api/v1/system/info` shows it.
- [ ] Jobs run at least once a minute during the test. The normal 15 minute schedule is too slow for dispatch and settlement.
- [ ] A disposable sandbox shipment with recorded outreach and reminder.
- [ ] Balance and renewal date recorded in the console on the same day.

## Approval request to send

> One English call to your approved phone (masked in the console), 60 seconds at most, costing up to ₹7.80 in credit. You will ask for a new delivery slot on a disposable sandbox shipment. With the default setting your yes is sent for review and nothing is written to Dellivery. Shall I place this one call?

A courier update from a call cannot be tested yet, because Sarvam's dashboard offers no transcript variable. See [confirmation evidence](SARVAM_INTEGRATION.md#confirmation-evidence).

## Record for each call

| Evidence | First call | Second call |
| --- | --- | --- |
| Handset rang and was answered | | |
| Automated identity stated | | |
| `voice_transcript_shape` (expect `NoneType`) | | |
| Offer read back and explicit yes | | |
| Courier operation and independent Dellivery read | Not expected | |
| Provider attempt ID, duration and status | | |
| Credits left before and after | | |

If the call connects without a verified courier change, report partial verification. One English call says nothing about Hindi, Hinglish or Tamil.
