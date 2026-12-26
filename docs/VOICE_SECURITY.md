# Voice security boundaries

| Boundary | Control |
| --- | --- |
| Destination | Only labelled Indian mobile numbers in `VOICE_TEST_ALLOWLIST`. The API accepts a label, never a number. The number is not stored, logged or returned. |
| Tool authentication | A static bearer secret of 32 or more characters, compared in constant time. Sarvam documents no request signing for tools. |
| Call binding | A random token valid for one call, stored only as a hash. It expires four minutes after dispatch with default settings and is bound to the first interaction ID seen. Tenant, shipment and episode come from the stored call, and request bodies that supply them are rejected. |
| Replay | Each request is identified by its content. Without a transcript, it is also numbered within the call, so only a repeat of the latest request counts as a retry. A retry returns the stored reply without running the turn again. A call accepts at most 60 recorded events. |
| Confirmation | Requires the current pending proposal, an unchanged revision, an explicit yes in the platform transcript, and agent speech after the offer. The default sends every spoken yes to a person, and so does any call without a platform transcript, which is every call today. |
| Courier writes | Only through the existing proposal, operation ledger, dispatch guard and independent read. |
| STOP, takeover, kill switch | Checked on every tool request and again just before a courier write. STOP itself is accepted before consent, after a refusal, while calling is paused and after a takeover. |
| Webhooks | Unsigned by the provider. Artioq requires a random per-call token inside the metadata, reads only routing fields, and uses the event only to trigger an authenticated status read. |
| Simulator | Separate mode in the database and API. Simulated confirmation still cannot authorise a write. |

## Residual risks

- The agent chooses the tool. If it reports a first-reply "stop calling me" as `declined`, the call ends but no opt-out is stored. The instructions now forbid this, which takes effect only once they are committed in Sarvam.
- The owner reported that the tool secret was exposed. Its replacement is **not verified**, because the tools answer 404 while voice is off. See [the setup guide](SARVAM_ACCOUNT_SETUP.md#3-secret).
- Sarvam documents no hang-up API. After STOP or takeover the line may stay open until the agent ends it, but no further action is accepted.
- Sarvam stores the agent variables, including the short-lived session token, and its own transcripts and recordings. Review its retention settings before calling anyone.
- A customer reply or STOP that arrives in the instant between the final check and the provider request cannot recall the call. The tools still refuse every action.
- Opt-out is scoped to the shipment, and Dellivery is told once. If its answer stays unclear after three checks, the timeline asks for human review.
- The hosted scheduler token was reported as exposed in an earlier diagnostic. It is not in Git history. The local secrets file has not changed since 23 December 2026, 16:57, so **rotation is not verified**. Rotate `CRON_JOB_TOKEN` in Render and cron-job.org before hosted acceptance.
- The GitHub repository is public. Keep secrets, pilot data and phone numbers out of it.
