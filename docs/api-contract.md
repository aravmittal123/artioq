# Dellivery TMS contract verification

Status: **blocked; no API contract verified**.

The URL supplied for the TMS sandbox did not resolve in DNS on 22 Dec 2026. The release repository also was unavailable to the current GitHub account. `POST /v1/sandbox/tenants` is mentioned in the supplied planning document, but this endpoint has not been confirmed against live documentation and was not called.

Do not treat the local `TMSProvider` protocol as an external API specification. Its method names are internal design choices. This document will be filled with observed methods, paths, authentication, request and response fields, pagination, limits, error cases, idempotency support, and reconciliation evidence once the sandbox is reachable.
