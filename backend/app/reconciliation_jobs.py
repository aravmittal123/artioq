"""Stage read-only verification atomically with a courier write reservation."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.demo_courier import is_demo
from app.models import Job


def queue_reconciliation(db, tenant_id, operation_id, ledger):
    db.execute(insert(Job).values(
        tenant_id=tenant_id, kind='tms_reconcile', idempotency_key=f'reconcile:{ledger}:{operation_id}',
        payload={'ledger': ledger, 'operation_id': str(operation_id)},
        due_at=datetime.now(timezone.utc) + timedelta(minutes=1),
    ).on_conflict_do_nothing(index_elements=['tenant_id', 'idempotency_key']))


def courier_linked(tenant_id):
    config = settings()
    return bool(tenant_id == config.tms_tenant_id and config.tms_api_key.get_secret_value())


def opt_out_key(shipment_id):
    return f'optout:{shipment_id}'


def queue_opt_out(db, conversation, shipment_id):
    """Commit the courier notice with the local opt-out when a courier account owns this shipment."""
    if not courier_linked(conversation.tenant_id) and not is_demo(db, conversation.tenant_id) and not db.scalar(
            text('SELECT 1 FROM eval_sessions WHERE conversation_id=:id'), {'id': conversation.id}):
        return
    db.execute(insert(Job).values(
        tenant_id=conversation.tenant_id, kind='tms_opt_out', idempotency_key=opt_out_key(shipment_id),
        payload={'conversation_id': conversation.id, 'shipment_id': shipment_id, 'dispatched': False},
        due_at=datetime.now(timezone.utc) + timedelta(minutes=1),
    ).on_conflict_do_nothing(index_elements=['tenant_id', 'idempotency_key']))
