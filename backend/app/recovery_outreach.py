"""Reminder simulator that records its output in the customer history."""
from datetime import datetime, timezone

from sqlalchemy import select

from app.brand_policy import shipment_policy
from app.models import Conversation, Job, Message, NDREvent, Shipment, TimelineEvent
from app.recovery import blocked
from app.recovery_copy import REMINDERS, opening


def simulate_first_contact(db, claimed: Job):
    job = db.scalar(select(Job).where(
        Job.id == claimed.id, Job.status == 'running', Job.attempts == claimed.attempts,
    ).with_for_update().execution_options(populate_existing=True))
    if job is None:
        return
    event = db.scalar(select(NDREvent).where(
        NDREvent.id == job.payload.get('event_id'), NDREvent.tenant_id == job.tenant_id,
    ).with_for_update())
    if event and not blocked(db, job.tenant_id, event.shipment_id):
        conversation = db.scalar(select(Conversation).where(
            Conversation.ndr_event_id == event.id, Conversation.tenant_id == job.tenant_id,
        ))
        if conversation is None:
            policy = shipment_policy(db, job.tenant_id, event.shipment_id)
            language = policy.language(db.scalar(select(Shipment.preferred_language).where(
                Shipment.id == event.shipment_id)))
            conversation = Conversation(tenant_id=job.tenant_id, ndr_event_id=event.id, state='CONTACTED',
                                        language=language)
            db.add(conversation)
            db.flush()
            db.add(Message(tenant_id=job.tenant_id, conversation_id=conversation.id,
                           actor='agent', channel='simulator', protected_text=opening(event.reason, language, policy.tone)))
    job.status, job.lease_until = 'completed', None
    db.commit()


def simulate_reminder(db, claimed: Job):
    conversation = db.scalar(select(Conversation).where(
        Conversation.id == claimed.payload.get('conversation_id'),
        Conversation.tenant_id == claimed.tenant_id,
    ).with_for_update())
    job = db.scalar(select(Job).where(
        Job.id == claimed.id, Job.status == 'running', Job.attempts == claimed.attempts,
    ).with_for_update().execution_options(populate_existing=True))
    if job is None:
        return
    if conversation and conversation.state in {'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'}:
        event = db.scalar(select(NDREvent).where(
            NDREvent.id == conversation.ndr_event_id, NDREvent.tenant_id == job.tenant_id,
        ))
        customer_replied = db.scalar(select(Message.id).where(
            Message.conversation_id == conversation.id, Message.tenant_id == job.tenant_id,
            Message.actor == 'customer',
        ).limit(1))
        if (event and not customer_replied and conversation.customer_token_expires_at
                and conversation.customer_token_expires_at > datetime.now(timezone.utc)
                and not blocked(db, job.tenant_id, event.shipment_id)):
            db.add(Message(tenant_id=job.tenant_id, conversation_id=conversation.id,
                           actor='agent', channel='simulator',
                           protected_text=REMINDERS.get(conversation.language, REMINDERS['en'])))
            db.add(TimelineEvent(tenant_id=job.tenant_id, shipment_id=event.shipment_id,
                                 event_type='simulated_reminder',
                                 metadata_json={'conversation_id': conversation.id, 'status': 'recorded'}))
    job.status, job.lease_until = 'completed', None
    db.commit()
