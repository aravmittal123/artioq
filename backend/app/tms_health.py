from sqlalchemy import text

from app.db import SessionLocal


def integration_state(metrics):
    if not metrics:
        return 'unknown'
    success = metrics['last_batch_success']
    failure = metrics['last_batch_failure']
    if failure and (not success or failure >= success):
        return 'degraded'
    return 'healthy' if success else 'unknown'


class RequestMetrics:
    def __init__(self):
        self.counts = dict(requests=0, latency_ms=0, rate_limited=0, server_errors=0, retries=0)

    def observe(self, status, latency_ms, retry):
        self.counts['requests'] += 1
        self.counts['latency_ms'] += latency_ms
        self.counts['rate_limited'] += status == 429
        self.counts['server_errors'] += status == 500
        self.counts['retries'] += retry


def record_health(tenant_id, *, success=None, requests=0, latency_ms=0,
                  rate_limited=0, server_errors=0, retries=0, duplicates=0):
    params = locals().copy()
    with SessionLocal.begin() as db:
        db.execute(text("""
            INSERT INTO tms_health(tenant_id, last_batch_success, last_batch_failure,
                requests, latency_ms, rate_limited, server_errors, retries, duplicates)
            VALUES (:tenant_id, CASE WHEN :success IS TRUE THEN clock_timestamp() END,
                CASE WHEN :success IS FALSE THEN clock_timestamp() END,
                :requests, :latency_ms, :rate_limited, :server_errors, :retries, :duplicates)
            ON CONFLICT (tenant_id) DO UPDATE SET
                last_batch_success=coalesce(excluded.last_batch_success,tms_health.last_batch_success),
                last_batch_failure=coalesce(excluded.last_batch_failure,tms_health.last_batch_failure),
                requests=tms_health.requests+excluded.requests,
                latency_ms=tms_health.latency_ms+excluded.latency_ms,
                rate_limited=tms_health.rate_limited+excluded.rate_limited,
                server_errors=tms_health.server_errors+excluded.server_errors,
                retries=tms_health.retries+excluded.retries,
                duplicates=tms_health.duplicates+excluded.duplicates
        """), params)
