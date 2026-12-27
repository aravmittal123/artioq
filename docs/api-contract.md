# Dellivery TMS contract verification

Verified against the live sandbox on 23 Dec 2026: https://d2fx6o52qv8n2b.cloudfront.net/ . The key is stored locally outside Git. Do not paste it into issues, logs, or chat.

The competition brief names a second address, https://em6eedf3kv.ap-south-1.awsapprunner.com . It has the same documentation, but on 27 Dec 2026 a key it issued was refused by the first address with HTTP 401. Artioq accepts keys from both: after a 401 it repeats the request once at the other address and then stays there for that key.

## Documented contract

Authentication: `Authorization: Bearer <key>`. `POST /v1/sandbox/tenants` with JSON `{"name":"Artioq development"}` issued a tenant ID and API key. The documentation states 30 requests/minute/key, HTTP 429 with `Retry-After`, intermittent 5xx responses, and `Idempotency-Key` on writes.

| Operation | Path and request |
|---|---|
| List NDRs | `GET /v1/ndr?status=open|closed&page=1&per_page=50`; optional `awb` filter |
| Shipment | `GET /v1/shipments/{awb}` |
| Reattempt | `POST /v1/shipments/{awb}/reattempt` with `date`, `slot`, `note` |
| Address | `POST /v1/shipments/{awb}/address` with `line1`, `landmark`, `city`, `pincode` |
| Prepaid | `POST /v1/shipments/{awb}/payment-mode` with `mode: prepaid` |
| Return to origin | `POST /v1/shipments/{awb}/rto` with `reason` |
| Opt out | `POST /v1/shipments/{awb}/opt-out` with `{}` |
| Serviceability | `GET /v1/pincodes/{pincode}` |
| Webhook | `POST /v1/webhooks` with `url` |
| Test event | `POST /v1/sandbox/ndr` with `reason_code`, `language`, `customer_name` |

The documentation permits reattempt dates from today through three days ahead in IST, except Sunday. Sandbox write observations are recorded below.

## Observed disposable write

Created a synthetic NDR using the development tenant. The shipment's initial `next_attempt` was null. A single reattempt POST with an idempotency header returned HTTP 200 and the fields `awb`, `status`, `next_attempt`, `address`, `payment_mode`, `payment_link`, and `opted_out`. A separate authenticated shipment GET returned `{"date":"2026-12-24","slot":"morning"}` in `next_attempt`, matching the request.

## Observed reads

- Authenticated `GET /v1/ndr?status=open&page=1&per_page=2` returned HTTP 200 with `data`, `page`, `per_page`, `total`, `next_page`; `data` had two items, `total` was 2000, and `next_page` was 2. Item fields: `ndr_id`, `awb`, `brand`, `reason_code`, `courier_remark`, `attempt_no`, `attempted_at`, `payment_mode`, `cod_amount`, `customer`, `address`, `items`.
- Authenticated `GET /v1/shipments/{awb}` for an AWB from the list returned HTTP 200. Top-level fields: `awb`, `brand`, `status`, `payment_mode`, `cod_amount`, `address`, `next_attempt`, `opted_out`, `timeline`. The `address` object contained `line1`, `city`, `pincode`.
- Authenticated `GET /v1/pincodes/110001` returned HTTP 200 with `pincode`, `valid`, `serviceable`; the observed values were `true` for valid and `false` for serviceable.

## Additional live checks

| Case | Observed result |
|---|---|
| Missing and invalid bearer credentials | Both returned HTTP 401. |
| Unknown shipment | HTTP 404. |
| Last open NDR page | HTTP 200 with null `next_page`. |
| Out-of-window reattempt date | HTTP 422. |
| Address update | An unserviceable pincode returned HTTP 422. A later serviceability check on a pincode drawn from the pilot pack succeeded. On a fresh disposable shipment, one correction returned HTTP 200. An independent GET confirmed the new street, landmark, city, and pincode against the request and confirmed that the street changed from its initial value. |
| Prepaid conversion | HTTP 200 with a payment link. Independent GET changed from `COD` to `PREPAID_PENDING`. No payment was submitted. |
| Return to origin | HTTP 200. Independent GET returned `RTO_CONFIRMED`. |
| Opt out and same-key replay | HTTP 200 with `opted_out: true` on independent GET. Replay returned HTTP 200 with an identical JSON response. |
| Transient server errors | The earlier scheduled live run recorded two HTTP 500s and recovered on retry. |

Provider HTTP 403 and live HTTP 429 headers remain unverified. Both response paths have deterministic transport tests. Webhook delivery is optional under the pilot brief. The sandbox was not deliberately overloaded.
