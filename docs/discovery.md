# Artioq discovery status

Artioq is a proposed multilingual failed-delivery recovery application for Dellivery. The intended users are operators supervising NDR cases and customers resolving failed attempts. The Phase 1 local foundation is running; actual NDR workflows are not implemented.

## Official-source access check (22 Dec 2026)

- The supplied GitHub release URL `https://github.com/neeraj0786/aiopen-r2-datasets/releases/tag/dellivery-v1` could not be opened. GitHub CLI reports both the release and repository unavailable to the current account.
- The supplied TMS host `https://d1koyi9gmfyw6w.cloudfront.net/` did not resolve to an address in DNS on this computer. No HTTP request to the sandbox could be made.
- Therefore the client brief, kickoff transcript, 2,000 events, 300 conversations, gold outcomes, and TMS schemas have **not** been inspected. No tenant or API key has been created.

## Decisions that remain blocked

Do not implement live TMS requests, claim benchmark scores, or expose customer outreach until the official files and API documentation are accessible. The next step is to obtain a working release or local copies and a reachable sandbox host, then record observed methods, fields, pagination, actions, write receipts, rate-limit semantics, and redacted examples in `docs/api-contract.md`.
