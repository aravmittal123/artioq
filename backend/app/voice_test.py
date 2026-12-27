"""Disposable sandbox parcels for the owner's genuine test call.

Nothing here places or schedules a call. The parcel gets the ordinary first message and reminder, and the owner approves
the call through `POST /voice/calls`, where every check in `voice_live` runs again.
"""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.brand_policy import shipment_policy
from app.config import settings
from app.db import get_db
from app.demo_courier import WEB_TEST_EVENT
from app.evaluator import record_reply
from app.models import Conversation, Job, NDREvent, Shipment, TimelineEvent, User, VoiceCall, VoiceControl
from app.recovery import queue_reminder
from app.recovery_copy import opening
from app.state import transition
from app.voice_live import evaluate, mask, maximum_charge, recipients
from app.voice_simulator import permitted_time
from app.web_chat_test import LINK_HOURS, NewTest, sandbox_admin, sandbox_parcel

router = APIRouter(prefix='/api/v1/tenants/{tenant_id}/voice-tests')
SHOWN = 3


def test_recipient():
    """The owner's phone. With several approved phones none is chosen for them."""
    approved = recipients()
    return next(iter(approved.items())) if len(approved) == 1 else ('', None)


@router.post('', status_code=201)
def create_voice_test(tenant_id: str, data: NewTest, user: User = Depends(sandbox_admin), db: Session = Depends(get_db)):
    user_id = user.id
    awb, event, conversation = sandbox_parcel(db, tenant_id, data)
    # A reminder needs an open customer link. This one is thrown away, so no reply in the chat can cancel the call.
    conversation.customer_token_hash = sha256(token_urlsafe(32).encode()).hexdigest()
    conversation.customer_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=LINK_HOURS)
    if conversation.state == 'NEW':
        conversation.state = transition(conversation.state, 'CONTACTED')
    # The shared test marker keeps the parcel out of every operational number.
    db.add(TimelineEvent(tenant_id=tenant_id, shipment_id=event.shipment_id, event_type=WEB_TEST_EVENT, metadata_json={
        'conversation_id': conversation.id, 'actor_id': user_id, 'status': 'voice'}))
    policy = shipment_policy(db, tenant_id, event.shipment_id)
    record_reply(db, conversation, opening(event.reason, conversation.language, policy.tone), 'chat')
    queue_reminder(db, conversation)
    db.commit()
    return {'awb': awb, 'event_id': event.id, 'conversation_id': conversation.id}


def describe(db, created_at, conversation, event, shipment, control, now):
    config = settings()
    call = db.scalar(select(VoiceCall).where(
        VoiceCall.tenant_id == conversation.tenant_id, VoiceCall.conversation_id == conversation.id, VoiceCall.mode == 'live',
        VoiceCall.status != 'blocked').order_by(VoiceCall.created_at.desc()).limit(1))
    blockers, ready = evaluate(db, conversation, shipment, test_recipient()[0], control, now)
    reminder = db.scalar(select(Job).where(
        Job.tenant_id == conversation.tenant_id, Job.idempotency_key == f'reminder:{conversation.id}',
        Job.status.in_(('pending', 'running'))))
    waiting = ready is None and reminder is not None
    response = timedelta(minutes=config.voice_response_minutes)
    earliest = max(reminder.due_at, now) + response if waiting else ready
    earliest = permitted_time(max(earliest, now)) if earliest else None
    if waiting:
        blockers.remove('reminder_missing')
    return {
        'awb': shipment.awb, 'event_id': event.id, 'conversation_id': conversation.id, 'reason': event.reason,
        'language': conversation.language, 'created_at': created_at, 'reminder_due_at': reminder.due_at if waiting else None,
        'reminder_recorded_at': ready - response if ready else None, 'earliest_at': earliest, 'waiting': waiting,
        'callable_now': not blockers and not waiting and earliest is not None and earliest <= now, 'blockers': blockers,
        'call': {'id': call.id, 'status': call.status} if call else None}


@router.get('')
def list_voice_tests(tenant_id: str, _: User = Depends(sandbox_admin), db: Session = Depends(get_db)):
    """The newest test parcels, with what still stops a call to the owner's phone."""
    config, now = settings(), datetime.now(timezone.utc)
    control = db.get(VoiceControl, tenant_id)
    label, number = test_recipient()
    rows = db.execute(select(TimelineEvent.created_at, Conversation, NDREvent, Shipment)
                      .join(Shipment, Shipment.id == TimelineEvent.shipment_id)
                      .join(NDREvent, NDREvent.shipment_id == Shipment.id)
                      .join(Conversation, Conversation.ndr_event_id == NDREvent.id)
                      .where(TimelineEvent.tenant_id == tenant_id, TimelineEvent.event_type == WEB_TEST_EVENT,
                             TimelineEvent.metadata_json['status'].as_string() == 'voice',
                             TimelineEvent.metadata_json['conversation_id'].as_string() == Conversation.id)
                      .order_by(TimelineEvent.created_at.desc()).limit(SHOWN)).all()
    return {'recipient': {'label': label, 'masked': mask(number)} if number else None, 'reserve_paise': maximum_charge(),
            'window': [config.voice_window_start_hour, config.voice_window_end_hour],
            'tests': [describe(db, *row, control, now) for row in rows]}
