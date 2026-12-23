"""Revalidate proposal ownership and consent in the dispatch reservation transaction."""
from sqlalchemy import select, text

from app.models import Conversation, NDREvent, OptOut, Proposal, Shipment, TimelineEvent, TMSOperation
from app.tms import TMSError


def lock_confirmed_proposal(db, tenant_id, proposal_id, action, awb=None):
    row = db.execute(
        select(Proposal, Conversation, NDREvent, Shipment)
        .join(Conversation, Conversation.id == Proposal.conversation_id)
        .join(NDREvent, NDREvent.id == Conversation.ndr_event_id)
        .join(Shipment, Shipment.id == NDREvent.shipment_id)
        .where(Proposal.id == str(proposal_id), Proposal.tenant_id == tenant_id,
               Conversation.tenant_id == tenant_id, NDREvent.tenant_id == tenant_id,
               Shipment.tenant_id == tenant_id)
        .with_for_update(of=Conversation)
    ).one_or_none()
    if not row:
        raise TMSError('operation_not_found')
    proposal, conversation, event, shipment = row
    db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:shipment))'), {'shipment': shipment.id})
    if (proposal.action != action or proposal.confirmation_status != 'confirmed'
            or proposal.revision != conversation.revision
            or (awb is not None and shipment.awb != awb)
            or conversation.owner != 'AI'
            or conversation.state not in {'AWAITING_CONFIRMATION', 'RESOLVED'}
            or db.scalar(select(OptOut.id).where(
                OptOut.tenant_id == tenant_id, OptOut.customer_ref == shipment.id,
                OptOut.scope == 'shipment',
            ))):
        raise TMSError('action_not_confirmed')
    conflicting_reattempt = db.scalar(text("""SELECT operation_id FROM tms_reattempts
        WHERE tenant_id=:tenant AND awb=:awb AND operation_id<>CAST(:proposal AS uuid)
          AND status='uncertain' LIMIT 1"""),
        {'tenant': tenant_id, 'awb': shipment.awb, 'proposal': str(proposal_id)})
    conflicting_action = db.scalar(
        select(TMSOperation.id).join(Proposal, Proposal.id == TMSOperation.proposal_id)
        .join(Conversation, Conversation.id == Proposal.conversation_id)
        .join(NDREvent, NDREvent.id == Conversation.ndr_event_id)
        .where(TMSOperation.tenant_id == tenant_id, TMSOperation.proposal_id != str(proposal_id),
               TMSOperation.status == 'uncertain', NDREvent.shipment_id == shipment.id).limit(1)
    )
    if conflicting_reattempt or conflicting_action:
        raise TMSError('operation_conflict')
    return proposal, shipment


def append_operation_event(db, tenant_id, shipment_id, operation_id, status):
    db.add(TimelineEvent(tenant_id=tenant_id, shipment_id=shipment_id, event_type='tms_operation',
                         metadata_json={'operation_id': str(operation_id), 'status': status}))
