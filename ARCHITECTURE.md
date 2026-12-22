# Artioq architecture

React/Vite serves the operator shell. FastAPI exposes tenant-scoped APIs. PostgreSQL stores domain state and a durable job queue. A separate worker claims jobs with `FOR UPDATE SKIP LOCKED` and leases. Alembic owns schema changes. External providers are represented by protocols and are not active in Phase 1.

Every business row carries a tenant ID. Access to shipments and conversations is resolved through authenticated membership. Customer access uses a separate, expiring token hash. State transitions and version fields prevent stale conversation updates. The TMS operation ledger is reserved for Phase 4; no Phase 1 route executes TMS writes.

Phase 0 must establish the real Dellivery contract before Phase 2. The evaluation routes are reserved for Phase 3. Production deployment requires a real HTTPS host, secret injection, database backup, and monitoring.
