# Dellivery TMS contract

**Blocked. No operations have been verified.**

The organizer links supplied in the Phase 2 brief were checked again. GitHub CLI returned `release not found` for `dellivery-v1`. DNS returned no A record for the sandbox hostname. The same URLs were inaccessible through web lookup. No TMS HTTP request or external write was performed.

- [Organizer pilot release](https://github.com/neeraj0786/aiopen-r2-datasets/releases/tag/dellivery-v1)
- [Organizer sandbox](https://d1koyi9gmfyw6w.cloudfront.net/)

| Operation or behavior | Classification | Evidence needed |
|---|---|---|
| `POST /v1/sandbox/tenants` | DOCUMENTED_NOT_TESTED | Organizer brief gives the path. Obtain the required headers and body, status codes, response schema, and key issuance procedure. |
| Authentication and shipment lookup | UNKNOWN | Official authentication header format, shipment lookup path, and sanitized authorized response |
| NDR listing and pagination | UNKNOWN | Listing path, cursor or page rules, stable episode identity, field types, ordering, and replay guarantees |
| Quota and errors | DOCUMENTED_NOT_TESTED | Brief states 30 requests per minute and intermittent HTTP 500s. Quota scope, headers and error schema require verification. |
| Reattempt, address and landmark changes, RTO, prepaid conversion | UNKNOWN | Supported operations, request and response schemas, authorization, and disposable test shipments |
| Idempotency, receipts, reconciliation and serviceability | UNKNOWN | Documentation and observed authoritative read-back on the sandbox |

No unsupported operation can be inferred from the inaccessible documentation. The existing Python `TMSProvider` describes a local interface. It supplies no external route or schema.
