"""Stage read-only verification atomically with a courier write reservation."""
from datetime import datetime, timedelta, timezone

from sqlalchemy.dialects.postgresql import insert

from app.models import Job


def queue_reconciliation(db, tenant_id, operation_id, ledger):
    db.execute(insert(Job).values(
        tenant_id=tenant_id, kind='tms_reconcile', idempotency_key=f'reconcile:{ledger}:{operation_id}',
        payload={'ledger': ledger, 'operation_id': str(operation_id)},
        due_at=datetime.now(timezone.utc) + timedelta(minutes=1),
    ).on_conflict_do_nothing(index_elements=['tenant_id', 'idempotency_key']))
