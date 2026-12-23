# Artioq discovery

Verified 23 Dec 2026 from the locally supplied `dellivery_pack_v1.1.zip` and the live Dellivery sandbox. The ZIP stays outside Git because it contains customer records.

The pack contains `README.md`, `client_brief.md`, `kickoff_transcript.md`, 2,000 NDR events in `ndr_events.jsonl`, and 300 sample conversations in `sample_conversations.jsonl`. Conversation records include a `gold` field; there is no separate gold outcomes file in this ZIP.

The client brief calls for failed-delivery outreach within 30 minutes, customer resolution by reschedule, address correction, or prepaid conversion, verified TMS write-back, and an operator view. It prohibits sharing personal information with AI providers, requires STOP handling, and excludes refunds and discounts. Reattempt slots are morning, afternoon, and evening, from today through three days ahead in IST, excluding Sundays.

The kickoff transcript specifies 50-record pages, 30 requests per minute per key, intermittent 5xx errors, write deduplication through `Idempotency-Key`, address completeness and serviceability checks, a payment link for prepaid conversion, and one reminder before escalation.

The ZIP README identifies the working sandbox at https://d2fx6o52qv8n2b.cloudfront.net/ . The previously supplied CloudFront hostname did not resolve. A dedicated development tenant and API key were created and stored outside the repository at `%LOCALAPPDATA%\Artioq\tms-tenant.json`. See [api-contract.md](api-contract.md) for observed responses and remaining checks.
