"""Local-only outbound voice lifecycle using the shared recovery engine."""
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.brand_policy import shipment_policy
from app.config import settings
from app.db import get_db
from app.models import Conversation, Job, Message, NDREvent, Proposal, Shipment, TimelineEvent, User, VoiceCall, VoiceCallEvent
from app.recovery import INDIA_TIME, Turn, blocked, offer_text, process_turn
from app.recovery_copy import outcome
from app.recovery_policy import TurnDecision
from app.security import current_user, require_membership
from app.voice_session import normalize_transcript, speech_render

router = APIRouter(prefix='/api/v1/tenants/{tenant_id}/voice-simulator')
TERMINAL = {'completed', 'no_answer', 'busy', 'failed', 'cancelled', 'blocked'}
TRANSITIONS = {
    'accepted': {'ringing', 'answered', 'no_answer', 'busy', 'failed', 'cancelled'},
    'ringing': {'answered', 'no_answer', 'busy', 'failed', 'cancelled'},
    'answered': {'active', 'completed', 'failed', 'cancelled'},
    'active': {'completed', 'failed', 'cancelled'},
}


def enabled():
    config = settings()
    return config.enable_voice and config.enable_voice_simulator and config.app_env != 'production'


def next_window(now, start, end):
    local = now.astimezone(INDIA_TIME)
    opening = local.replace(hour=start, minute=0, second=0, microsecond=0)
    if start <= local.hour < end:
        return now
    return opening + timedelta(days=1) if local.hour >= end else opening


def permitted_time(earliest):
    config = settings()
    return next_window(earliest, config.voice_window_start_hour, config.voice_window_end_hour)


def lock_episode(db, tenant_id, conversation_id):
    return db.execute(
        select(Conversation, NDREvent, Shipment)
        .join(NDREvent, NDREvent.id == Conversation.ndr_event_id)
        .join(Shipment, Shipment.id == NDREvent.shipment_id)
        .where(Conversation.id == conversation_id, Conversation.tenant_id == tenant_id,
               NDREvent.tenant_id == tenant_id, Shipment.tenant_id == tenant_id)
        .with_for_update(of=Conversation)
    ).one_or_none()


def episode_blockers(db, conversation, shipment):
    """Return every episode-level reason not to call, and when the response window ends."""
    tenant_id = conversation.tenant_id
    messages = select(Message.id).where(Message.tenant_id == tenant_id,
                                        Message.conversation_id == conversation.id)
    reasons = []
    if conversation.owner != 'AI':
        reasons.append('human_takeover')
    if conversation.state not in {'CONTACTED', 'AWAITING_CONFIRMATION'}:
        reasons.append('conversation_state')
    if shipment.status.lower() in {'delivered', 'resolved', 'rto_confirmed', 'closed'}:
        reasons.append('ndr_not_active')
    if blocked(db, tenant_id, shipment.id):
        reasons.append('opted_out')
    if not shipment_policy(db, tenant_id, shipment.id).allow_voice:
        reasons.append('brand_disallows_voice')
    if db.scalar(messages.where(Message.actor == 'customer').limit(1)):
        reasons.append('customer_replied')
    if not db.scalar(messages.where(Message.actor == 'agent', Message.channel.in_(('simulator', 'chat'))).limit(1)):
        reasons.append('outreach_missing')
    reminders = db.scalars(select(TimelineEvent).where(
        TimelineEvent.tenant_id == tenant_id, TimelineEvent.shipment_id == shipment.id,
        TimelineEvent.event_type == 'simulated_reminder',
    ).order_by(TimelineEvent.created_at.desc()))
    ready = next((item.created_at + timedelta(minutes=settings().voice_response_minutes) for item in reminders
                  if item.metadata_json.get('conversation_id') == conversation.id), None)
    if ready is None:
        reasons.append('reminder_missing')
    return reasons, ready


def eligible_at(db, conversation, shipment):
    reasons, ready = episode_blockers(db, conversation, shipment)
    return None if reasons else ready


def append(db, call, key, kind):
    db.add(VoiceCallEvent(call_id=call.id, event_key=key, kind=kind))


def present(call):
    return {'id': call.id, 'conversation_id': call.conversation_id, 'mode': 'simulator',
            'status': call.status, 'scheduled_at': call.scheduled_at,
            'answered_at': call.answered_at, 'ended_at': call.ended_at}


class Schedule(BaseModel):
    model_config = ConfigDict(extra='forbid')
    conversation_id: UUID
    synthetic_only: Literal[True]


@router.get('/calls')
def calls(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not enabled():
        raise HTTPException(404, 'Voice simulator disabled')
    require_membership(tenant_id, user, db)
    return [present(call) for call in db.scalars(select(VoiceCall).where(
        VoiceCall.tenant_id == tenant_id, VoiceCall.mode == 'simulator').order_by(VoiceCall.created_at.desc()).limit(100))]


@router.post('/calls')
def schedule(tenant_id: str, data: Schedule, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not enabled():
        raise HTTPException(404, 'Voice simulator disabled')
    require_membership(tenant_id, user, db, roles=('admin',))
    episode = lock_episode(db, tenant_id, str(data.conversation_id))
    if episode is None:
        raise HTTPException(404, 'Conversation not found')
    conversation, _, shipment = episode
    previous = db.scalar(select(VoiceCall).where(VoiceCall.conversation_id == conversation.id,
                                                VoiceCall.tenant_id == tenant_id,
                                                VoiceCall.mode == 'simulator'))
    if previous:
        return present(previous)
    ready = eligible_at(db, conversation, shipment)
    if ready is None:
        raise HTTPException(409, 'Conversation is ineligible')
    scheduled = permitted_time(max(ready, datetime.now(timezone.utc)))
    call = VoiceCall(tenant_id=tenant_id, conversation_id=conversation.id, authorized_by=user.id,
                     status='scheduled', scheduled_at=scheduled)
    db.add(call)
    db.flush()
    append(db, call, 'scheduled', 'scheduled')
    db.add(Job(tenant_id=tenant_id, kind='voice_simulator', idempotency_key=f'voice:{call.id}',
               due_at=scheduled, payload={'call_id': call.id}))
    db.commit()
    return present(call)


def run_scheduled_call(db, claimed):
    call_ref = db.scalar(select(VoiceCall).where(VoiceCall.id == claimed.payload.get('call_id'),
                                               VoiceCall.tenant_id == claimed.tenant_id,
                                                 VoiceCall.mode == 'simulator'))
    episode = lock_episode(db, claimed.tenant_id, call_ref.conversation_id) if call_ref else None
    job = db.scalar(select(Job).where(Job.id == claimed.id, Job.status == 'running',
                    Job.attempts == claimed.attempts).with_for_update().execution_options(populate_existing=True))
    if job is None:
        return
    call = db.scalar(select(VoiceCall).where(VoiceCall.id == call_ref.id)
                     .with_for_update().execution_options(populate_existing=True)) if call_ref else None
    if call and claimed.payload.get('expire') is True:
        if call.status in {'answered', 'active'}:
            call.status = 'completed'
            call.ended_at = datetime.now(timezone.utc)
            call.presented_proposal_id = None
            append(db, call, 'time_limit', 'time_limit')
    elif call and call.status == 'scheduled':
        ready = eligible_at(db, episode[0], episode[2]) if enabled() and episode else None
        now = datetime.now(timezone.utc)
        if ready and (due := permitted_time(max(ready, now))) > now:
            job.status, job.lease_until, job.due_at = 'pending', None, due
            call.scheduled_at = due
            db.commit()
            return
        call.status = 'accepted' if ready else 'blocked'
        if not ready:
            call.ended_at = now
        append(db, call, 'dispatch', call.status)
    job.status, job.lease_until = 'completed', None
    db.commit()


class Event(BaseModel):
    model_config = ConfigDict(extra='forbid')
    event_id: UUID
    kind: Literal['ringing', 'answered', 'consent', 'decline_consent', 'completed', 'no_answer', 'busy',
                  'failed', 'cancelled', 'partial', 'final', 'interrupted', 'silence']
    transcript: str | None = Field(default=None, max_length=2000)

    @model_validator(mode='after')
    def transcript_scope(self):
        if self.kind == 'final' and not (self.transcript and self.transcript.strip()):
            raise ValueError('A final transcript is required')
        if self.kind not in {'final', 'partial'} and self.transcript is not None:
            raise ValueError('Transcript is only accepted on speech events')
        return self


@router.post('/calls/{call_id}/events')
def apply_event(tenant_id: str, call_id: UUID, data: Event,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not enabled():
        raise HTTPException(404, 'Voice simulator disabled')
    require_membership(tenant_id, user, db, roles=('admin',))
    return advance_call(db, tenant_id, call_id, data)


def advance_call(db, tenant_id, call_id, data):
    """Apply one simulated call event. It never dials, and a simulated yes cannot reach a courier."""
    scope = select(VoiceCall).where(VoiceCall.id == str(call_id), VoiceCall.tenant_id == tenant_id,
                                    VoiceCall.mode == 'simulator')
    call_ref = db.scalar(scope)
    episode = lock_episode(db, tenant_id, call_ref.conversation_id) if call_ref else None
    if episode is None:
        raise HTTPException(404, 'Call not found')
    call = db.scalar(scope.with_for_update().execution_options(populate_existing=True))
    if db.scalar(select(VoiceCallEvent.id).where(
        VoiceCallEvent.call_id == call.id, VoiceCallEvent.event_key == str(data.event_id),
    )):
        return present(call)
    conversation, ndr, shipment = episode
    now = datetime.now(timezone.utc)
    reply = None
    next_status = {'consent': 'active', 'decline_consent': 'cancelled'}.get(data.kind, data.kind)
    if call.status in TERMINAL:
        raise HTTPException(409, 'Call has ended')
    if data.kind == 'decline_consent' and call.status != 'answered':
        raise HTTPException(409, 'Consent has not been requested')
    if (conversation.owner != 'AI' or blocked(db, tenant_id, shipment.id)
            or not shipment_policy(db, tenant_id, shipment.id).allow_voice
            or (call.answered_at and now >= call.answered_at + timedelta(seconds=settings().voice_call_limit_seconds))):
        next_status = 'cancelled'
    elif data.kind in {'partial', 'final', 'interrupted', 'silence'}:
        if call.status != 'active':
            raise HTTPException(409, 'Voice consent required')
        next_status = call.status
        if data.kind in {'interrupted', 'silence'}:
            call.presented_proposal_id = None
        if data.kind == 'final':
            transcript = normalize_transcript(data.transcript)
            result = process_turn(db, conversation, ndr, Turn(
                text=transcript, proposal_id=call.presented_proposal_id,
            ), channel='voice', commit=False, notify_courier=False)
            if result['decision'] == TurnDecision.STOP_CONTACT:
                reply = outcome('stop', conversation.language)
                next_status = 'cancelled'
            elif result['decision'] == TurnDecision.CONFIRMED:
                # No simulated consent can authorize an external courier mutation.
                proposal = db.get(Proposal, call.presented_proposal_id)
                proposal.confirmation_status = 'superseded'
                conversation.revision += 1
                conversation.state = 'COLLECTING'
                reply = 'Confirmation recorded for the simulation.'
                call.presented_proposal_id = None
            else:
                reply = result.get('reply') or outcome('clarify', conversation.language)
                # A spoken yes answers the last thing the customer heard.
                offered = db.get(Proposal, call.presented_proposal_id) if call.presented_proposal_id else None
                if result.get('proposal'):
                    call.presented_proposal_id = result['proposal']['proposal_id']
                elif not offered or offer_text(offered, conversation.language) not in reply:
                    call.presented_proposal_id = None
    elif not (next_status in TRANSITIONS.get(call.status, set())
              or call.status == 'scheduled' and next_status == 'cancelled'):
        raise HTTPException(409, 'Out-of-order call event')
    call.status = next_status
    if next_status == 'answered':
        call.answered_at = now
        db.add(Job(tenant_id=tenant_id, kind='voice_simulator',
                   idempotency_key=f'voice-expiry:{call.id}',
                   due_at=now + timedelta(seconds=settings().voice_call_limit_seconds),
                   payload={'call_id': call.id, 'expire': True}))
    if next_status in TERMINAL:
        call.ended_at = now
        call.presented_proposal_id = None
    kind = 'cancelled' if next_status == 'cancelled' and data.kind != 'decline_consent' else data.kind
    append(db, call, str(data.event_id), kind)
    db.commit()
    result = present(call)
    if reply:
        result['reply'] = speech_render(reply, conversation.language)
    return result
