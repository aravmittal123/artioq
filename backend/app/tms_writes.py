"""Persist intent before dispatch and reconcile with read-only requests."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select, text
from pydantic import ValidationError

from app.config import settings
from app.db import SessionLocal
from app.models import Conversation, Membership, NDREvent, OptOut, Proposal, Shipment, User
from app.tms import Attempt, Gateway, TMSError, UncertainWrite
from app.tms_sync import PostgresBudget
from app.tms_health import RequestMetrics, record_health
from app.write_authorization import append_operation_event, dispatch_guard, lock_confirmed_proposal
from app.reconciliation_jobs import queue_reconciliation


def _confirmed_action(tenant_id, actor_id, proposal_id):
    with SessionLocal() as db:
        allowed = db.scalar(select(Membership.id).join(User, User.id == Membership.user_id).where(
            Membership.tenant_id == tenant_id, Membership.user_id == actor_id,
            Membership.role.in_(('admin', 'operator')), User.active.is_(True),
        ))
        if not allowed:
            raise TMSError('forbidden')
        row = db.execute(
            select(Proposal, Shipment.awb, Conversation.revision, Shipment.id, Conversation.state)
            .join(Conversation, Conversation.id == Proposal.conversation_id)
            .join(NDREvent, NDREvent.id == Conversation.ndr_event_id)
            .join(Shipment, Shipment.id == NDREvent.shipment_id)
            .where(Proposal.id == str(proposal_id), Proposal.tenant_id == tenant_id,
                   Conversation.tenant_id == tenant_id, NDREvent.tenant_id == tenant_id,
                   Shipment.tenant_id == tenant_id)
        ).one_or_none()
        if row is None:
            raise TMSError('operation_not_found')
        proposal, awb, revision, shipment_id, state = row
        if state == 'OPTED_OUT' or db.scalar(select(OptOut.id).where(
            OptOut.tenant_id == tenant_id, OptOut.customer_ref == shipment_id,
            OptOut.scope == 'shipment',
        )):
            raise TMSError('action_not_confirmed')
        if (proposal.action != 'reattempt' or proposal.confirmation_status != 'confirmed'
                or proposal.revision != revision):
            raise TMSError('action_not_confirmed')
        try:
            return awb, Attempt.model_validate(proposal.payload)
        except ValidationError:
            raise TMSError('invalid_action') from None


async def recover_confirmed_reattempt(tenant_id: str, actor_id: str, proposal_id: UUID,
                                      *, reconcile: bool = False) -> str:
    """Apply an existing confirmed proposal, using its UUID as operation identity."""
    awb, attempt = await asyncio.to_thread(_confirmed_action, tenant_id, actor_id, proposal_id)
    config = settings()
    key = config.tms_api_key.get_secret_value()
    if config.tms_tenant_id != tenant_id or not key:
        raise TMSError('integration_unavailable')
    metrics = RequestMetrics()
    try:
        async with Gateway(key, PostgresBudget(key, config.app_secret_key), observe=metrics.observe) as gateway:
            if reconcile:
                return await reconcile_reattempt(gateway, tenant_id, proposal_id)
            return await submit_reattempt(gateway, tenant_id, awb, attempt, proposal_id,
                                          require_confirmed=True)
    finally:
        if metrics.counts['requests']:
            await asyncio.to_thread(record_health, tenant_id, **metrics.counts)


def _reserve(operation_id, tenant_id, awb, attempt, require_confirmed=False):
    params = dict(operation=operation_id, tenant=tenant_id, awb=awb,
                  date=attempt.date, slot=attempt.slot)
    with SessionLocal.begin() as db:
        if require_confirmed:
            proposal, shipment = lock_confirmed_proposal(db, tenant_id, operation_id, 'reattempt', awb)
            if Attempt.model_validate(proposal.payload) != attempt:
                raise TMSError('action_not_confirmed')
            today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
            if not today <= attempt.date <= today + timedelta(days=3) or attempt.date.weekday() == 6:
                raise TMSError('invalid_action')
        created = db.scalar(text("""
            INSERT INTO tms_reattempts(operation_id, tenant_id, awb, attempt_date, slot, status)
            VALUES (:operation, :tenant, :awb, :date, :slot, 'uncertain')
            ON CONFLICT DO NOTHING RETURNING operation_id
        """), params)
        row = db.execute(text("""
            SELECT awb, attempt_date, slot, status FROM tms_reattempts
            WHERE operation_id=:operation AND tenant_id=:tenant
        """), params).one_or_none()
        if row is None or (row.awb, row.attempt_date, row.slot) != (awb, attempt.date, attempt.slot):
            raise TMSError('operation_conflict')
        if created and require_confirmed:
            append_operation_event(db, tenant_id, shipment.id, operation_id, 'reserved')
            queue_reconciliation(db, tenant_id, operation_id, 'reattempt')
        return bool(created), row.status


def _finish(operation_id, tenant_id, status):
    with SessionLocal.begin() as db:
        current = db.execute(text("""
            UPDATE tms_reattempts SET status=:status, updated_at=clock_timestamp()
            WHERE operation_id=:operation AND tenant_id=:tenant AND status='uncertain'
            RETURNING status, awb
        """), dict(operation=operation_id, tenant=tenant_id, status=status)).one_or_none()
        if current is not None:
            shipment_id = db.scalar(select(Shipment.id).where(Shipment.tenant_id == tenant_id,
                                                               Shipment.awb == current.awb))
            append_operation_event(db, tenant_id, shipment_id, operation_id, current.status)
            return current.status
        return db.scalar(text("""
            SELECT status FROM tms_reattempts WHERE operation_id=:operation AND tenant_id=:tenant
        """), dict(operation=operation_id, tenant=tenant_id))


async def submit_reattempt(gateway: Gateway, tenant_id: str, awb: str,
                           attempt: Attempt, operation_id: UUID, *, require_confirmed=False) -> str:
    """Call from a trusted service after authorizing the tenant and shipment."""
    created, status = await asyncio.to_thread(_reserve, operation_id, tenant_id, awb, attempt, require_confirmed)
    if not created:
        return status
    try:
        dispatch_options = {}
        if require_confirmed:
            dispatch_options['before_dispatch'] = dispatch_guard(
                tenant_id, operation_id, 'reattempt', awb, attempt.model_dump(mode='json'),
            )
        reply = await gateway.reattempt(awb, attempt, str(operation_id), **dispatch_options)
    except UncertainWrite:
        return 'uncertain'
    except TMSError as error:
        status = await asyncio.to_thread(_finish, operation_id, tenant_id, 'rejected')
        if error.category == 'rate_limited':
            raise  # Nothing was changed, but the slot was not refused either. The caller must not say so.
        return status
    if reply.awb == awb and reply.next_attempt == attempt:
        return await asyncio.to_thread(_finish, operation_id, tenant_id, 'verified')
    return 'uncertain'


def _load(operation_id, tenant_id):
    with SessionLocal() as db:
        return db.execute(text("""
            SELECT awb, attempt_date, slot, status FROM tms_reattempts
            WHERE operation_id=:operation AND tenant_id=:tenant
        """), dict(operation=operation_id, tenant=tenant_id)).one_or_none()


async def reconcile_reattempt(gateway: Gateway, tenant_id: str, operation_id: UUID) -> str:
    row = await asyncio.to_thread(_load, operation_id, tenant_id)
    if row is None:
        raise TMSError('operation_not_found')
    if row.status != 'uncertain':
        return row.status
    shipment = await gateway.get_shipment(row.awb)
    if shipment.next_attempt == Attempt(date=row.attempt_date, slot=row.slot):
        return await asyncio.to_thread(_finish, operation_id, tenant_id, 'observed_match')
    return 'uncertain'
