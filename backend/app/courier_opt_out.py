"""Tell Dellivery once that a customer opted out. Artioq stops its own contact before any of this runs."""
import asyncio
import logging

from sqlalchemy import select, text, update

from app.config import settings
from app.db import SessionLocal
from app.demo_courier import DemoKey, demo_gateway
from app.models import Conversation, Job, NDREvent, Shipment, TimelineEvent
from app.reconciliation_jobs import opt_out_key
from app.tms import Gateway, TMSError
from app.tms_reconciliation import ReconciliationTarget, credential_for
from app.tms_sync import PostgresBudget

REPLY_SECONDS = 12
logger = logging.getLogger(__name__)


def _record(db, tenant_id, shipment_id, status):
    db.add(TimelineEvent(tenant_id=tenant_id, shipment_id=shipment_id, event_type='courier_opt_out',
                         metadata_json={'status': status}))


def _job(tenant_id, shipment_id):
    return select(Job).where(Job.tenant_id == tenant_id, Job.idempotency_key == opt_out_key(shipment_id))


def _claim(tenant_id, shipment_id):
    """Record the dispatch before it happens, so a crash or a second worker reads instead of sending again."""
    with SessionLocal.begin() as db:
        job = db.scalar(_job(tenant_id, shipment_id).with_for_update())
        if job is None or job.status == 'completed' or job.payload.get('dispatched'):
            raise TMSError('operation_conflict')
        job.payload = {**job.payload, 'dispatched': True}
        _record(db, tenant_id, shipment_id, 'reserved')


def _release(tenant_id, shipment_id):
    with SessionLocal.begin() as db:
        job = db.scalar(_job(tenant_id, shipment_id).with_for_update())
        job.payload = {**job.payload, 'dispatched': False}


def _verify(tenant_id, shipment_id):
    with SessionLocal.begin() as db:
        changed = db.scalar(update(Job).where(
            Job.tenant_id == tenant_id, Job.idempotency_key == opt_out_key(shipment_id), Job.status != 'completed',
        ).values(status='completed', lease_until=None).returning(Job.id))
        if changed:
            _record(db, tenant_id, shipment_id, 'verified')


def _dispatched(tenant_id, shipment_id):
    with SessionLocal() as db:
        job = db.scalar(_job(tenant_id, shipment_id))
        return job and (job.status, bool(job.payload.get('dispatched')))


async def send_opt_out(gateway, tenant_id, shipment_id, awb) -> bool:
    """Send at most one opt-out, then trust only what the courier reports back."""
    progress = await asyncio.to_thread(_dispatched, tenant_id, shipment_id)
    if progress is None:
        return False
    if progress[0] == 'completed':
        return True
    if not progress[1]:
        claimed = False

        async def before_dispatch():
            nonlocal claimed
            if not claimed:
                await asyncio.to_thread(_claim, tenant_id, shipment_id)
                claimed = True

        try:
            await gateway.opt_out(awb, opt_out_key(shipment_id), before_dispatch=before_dispatch)
        except TMSError as error:
            if claimed and error.category == 'rate_limited':
                # The courier refused to process the request, so sending it later is not a repeat.
                await asyncio.to_thread(_release, tenant_id, shipment_id)
                return False
            if not claimed and error.category != 'operation_conflict':
                return False
    if (await gateway.get_shipment(awb)).opted_out:
        await asyncio.to_thread(_verify, tenant_id, shipment_id)
        return True
    return False


async def notify_courier(gateway, tenant_id, shipment_id, awb):
    """Try during the customer's turn. The queued job finishes the work if this does not."""
    try:
        async with asyncio.timeout(REPLY_SECONDS), gateway:
            return await send_opt_out(gateway, tenant_id, shipment_id, awb)
    except (TMSError, TimeoutError):
        return False


async def run_opt_out_job(tenant_id, payload) -> bool:
    with SessionLocal() as db:
        row = db.execute(select(Shipment, Conversation.id).join(NDREvent, NDREvent.shipment_id == Shipment.id).join(
            Conversation, Conversation.ndr_event_id == NDREvent.id).where(
            Conversation.id == payload.get('conversation_id'), Conversation.tenant_id == tenant_id,
            Shipment.tenant_id == tenant_id)).one_or_none()
        if row is None:
            raise TMSError('invalid_action')
        shipment, conversation_id = row
        sealed = db.scalar(text('SELECT sealed_key FROM eval_sessions WHERE conversation_id=:id'), {'id': conversation_id})
    key = credential_for(ReconciliationTarget(shipment, 'opt-out', {}, sealed, conversation_id))
    async with (demo_gateway(key) if isinstance(key, DemoKey)
                else Gateway(key, PostgresBudget(key, settings().app_secret_key))) as gateway:
        return await send_opt_out(gateway, tenant_id, shipment.id, shipment.awb)


def record_exhausted_opt_out(db, job):
    if shipment_id := job.payload.get('shipment_id'):
        _record(db, job.tenant_id, shipment_id, 'requires_human_review')
