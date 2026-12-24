"""Resolve uncertain operations by reading Dellivery state. This module never dispatches a write."""
from dataclasses import dataclass
from uuid import UUID

from cryptography.fernet import InvalidToken
from sqlalchemy import select, text

from app.config import settings
from app.db import SessionLocal
from app.eval_credentials import credential_cipher
from app.evaluator_actions import finish, match, validated_payload
from app.models import Conversation, NDREvent, Proposal, Shipment, TMSOperation
from app.tms import Gateway, TMSError
from app.tms_sync import PostgresBudget
from app.tms_writes import _load, reconcile_reattempt
from app.write_authorization import append_operation_event


@dataclass(frozen=True)
class ReconciliationTarget:
    shipment: Shipment
    action: str
    payload: dict
    sealed_key: str | None
    conversation_id: str | None


def target_for(tenant_id, operation_id, ledger):
    with SessionLocal() as db:
        proposal = db.execute(select(Proposal, Shipment).join(
            Conversation, Conversation.id == Proposal.conversation_id,
        ).join(NDREvent, NDREvent.id == Conversation.ndr_event_id).join(
            Shipment, Shipment.id == NDREvent.shipment_id,
        ).where(Proposal.tenant_id == tenant_id, Proposal.id == str(operation_id),
                Conversation.tenant_id == tenant_id, NDREvent.tenant_id == tenant_id,
                Shipment.tenant_id == tenant_id)).one_or_none()
        if ledger == 'action':
            status = db.scalar(select(TMSOperation.status).where(
                TMSOperation.tenant_id == tenant_id, TMSOperation.proposal_id == str(operation_id)))
            if status != 'uncertain':
                return None
            if proposal is None or proposal[0].action not in {'address', 'payment-mode', 'rto'}:
                raise TMSError('invalid_action')
            shipment = proposal[1]
        else:
            row = _load(operation_id, tenant_id)
            if row is None or row.status != 'uncertain':
                return None
            shipment = db.scalar(select(Shipment).where(Shipment.tenant_id == tenant_id, Shipment.awb == row.awb))
            if shipment is None or (proposal and shipment.id != proposal[1].id):
                raise TMSError('invalid_action')
        conversation_id = proposal[0].conversation_id if proposal else None
        sealed = db.scalar(text('SELECT sealed_key FROM eval_sessions WHERE conversation_id=:id'),
                           {'id': conversation_id}) if conversation_id else None
        action = proposal[0].action if proposal else 'reattempt'
        payload = validated_payload(action, proposal[0].payload) if ledger == 'action' else {}
        return ReconciliationTarget(shipment, action, payload, sealed, conversation_id)


def credential_for(target):
    config = settings()
    if target.sealed_key is not None:
        try:
            clear = credential_cipher().decrypt(
                target.sealed_key.encode()).decode()
            binding, key = clear.split('\n', 1)
            if binding == target.conversation_id and key:
                return key
        except (InvalidToken, ValueError):
            pass
        raise TMSError('integration_unavailable')
    if config.tms_tenant_id == target.shipment.tenant_id and config.tms_api_key.get_secret_value():
        return config.tms_api_key.get_secret_value()
    raise TMSError('integration_unavailable')


async def reconcile_operation(tenant_id, payload):
    ledger = payload.get('ledger')
    if ledger not in {'action', 'reattempt'}:
        raise TMSError('invalid_action')
    try:
        operation_id = UUID(payload['operation_id'])
    except (KeyError, TypeError, ValueError):
        raise TMSError('invalid_action') from None
    target = target_for(tenant_id, operation_id, ledger)
    if target is None:
        return True
    key = credential_for(target)
    async with Gateway(key, PostgresBudget(key, settings().app_secret_key)) as gateway:
        if ledger == 'reattempt':
            return await reconcile_reattempt(gateway, tenant_id, operation_id) != 'uncertain'
        current = await gateway.get_shipment(target.shipment.awb)
        if match(current, target.action, target.payload):
            finish(str(operation_id), target.shipment, 'observed_match')
            return True
    return False


def record_exhausted_reconciliation(db, job):
    try:
        operation_id = UUID(job.payload['operation_id'])
        ledger = job.payload['ledger']
        if ledger not in {'action', 'reattempt'}:
            return
        target = target_for(job.tenant_id, operation_id, ledger)
    except (KeyError, ValueError, TypeError, TMSError):
        return
    if target:
        append_operation_event(db, job.tenant_id, target.shipment.id, operation_id, 'requires_human_review')
