"""Persistent customer recovery turns and operator-created proposals."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.config import settings
from app.demo_courier import DemoKey, is_demo
from app.address_dialogue import draft_of
from app.brand_policy import shipment_policy
from app.models import Conversation, Job, Message, NDREvent, OptOut, Outcome, Proposal, Shipment, TimelineEvent, TMSOperation, User
from app.recovery_copy import outcome
from app.recovery_intent import Intent, interpret
from app.recovery_language import is_neutral, is_rejection, resolve_day
from app.recovery_policy import TurnDecision, decide_turn, nonwrite_outcome
from app.reconciliation_jobs import courier_linked, queue_opt_out
from app.security import CONSOLE, bearer, current_user, require_membership
from app.state import transition
from app.tms import Attempt

router = APIRouter()
INDIA_TIME = timezone(timedelta(hours=5, minutes=30))

REPLIES = {
    'en': ('Could you confirm delivery on {date} in the {slot}?', 'What day and time would work for delivery?'),
    'hi': ('क्या {date} को {slot} डिलीवरी ठीक रहेगी? पुष्टि के लिए हाँ लिखें।', 'डिलीवरी के लिए कौन सा दिन और समय ठीक रहेगा?'),
    'hinglish': ('{date} ko {slot} delivery theek rahegi?', 'Delivery ke liye kaunsa din aur time theek rahega?'),
    'ta': ('{date} அன்று {slot} டெலிவரி செய்யலாமா? உறுதிப்படுத்த ஆம் என்று பதிலளியுங்கள்.', 'டெலிவரிக்கு எந்த நாள், எந்த நேரம் வசதியாக இருக்கும்?'),
}
SLOT_NAMES = {
    'hi': {'morning': 'सुबह', 'afternoon': 'दोपहर', 'evening': 'शाम'},
    'hinglish': {'morning': 'subah', 'afternoon': 'dopahar', 'evening': 'shaam'},
    'ta': {'morning': 'காலை', 'afternoon': 'மதியம்', 'evening': 'மாலை'},
}


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    proposal_id: UUID | None = None


class OwnershipRequest(BaseModel):
    reason: Literal['operator_review', 'customer_request', 'resolution_check'] = 'operator_review'


def cancel_reminder(db, conversation):
    db.execute(update(Job).where(
        Job.tenant_id == conversation.tenant_id,
        Job.idempotency_key == f'reminder:{conversation.id}',
        Job.status.in_(('pending', 'running')),
    ).values(status='cancelled', lease_until=None))


def blocked(db, tenant_id, shipment_id):
    return db.scalar(select(OptOut.id).where(
        OptOut.tenant_id == tenant_id, OptOut.customer_ref == shipment_id,
        OptOut.scope == 'shipment',
    )) is not None


@router.post('/api/v1/tenants/{tenant_id}/conversations/{conversation_id}/ownership/{action}')
def set_recovery_owner(tenant_id: str, conversation_id: str, action: Literal['takeover', 'release'],
                       data: OwnershipRequest | None = None,
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    row = db.execute(select(Conversation, NDREvent).join(NDREvent, NDREvent.id == Conversation.ndr_event_id)
        .where(Conversation.id == conversation_id, Conversation.tenant_id == tenant_id,
               NDREvent.tenant_id == tenant_id).with_for_update(of=Conversation)).one_or_none()
    if not row:
        raise HTTPException(404, 'Conversation not found')
    conversation, event = row
    if not db.scalar(select(Shipment.id).where(Shipment.id == event.shipment_id, Shipment.tenant_id == tenant_id)):
        raise HTTPException(404, 'Shipment not found')
    previous = conversation.state
    if action == 'release':
        if conversation.state != 'HUMAN_OWNED' or blocked(db, tenant_id, event.shipment_id):
            raise HTTPException(409, 'Conversation cannot return to automation')
        conversation.state = transition(conversation.state, 'COLLECTING')
        conversation.owner = 'AI'
    else:
        if conversation.state not in {'NEW', 'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION', 'NEEDS_REVIEW'}:
            raise HTTPException(409, 'Conversation cannot be taken over')
        conversation.state = 'HUMAN_OWNED'
        conversation.owner = 'HUMAN'
    proposal = db.scalar(select(Proposal).where(
        Proposal.conversation_id == conversation.id, Proposal.tenant_id == tenant_id,
        Proposal.revision == conversation.revision,
    ))
    if proposal and proposal.confirmation_status in {'pending', 'collecting'}:
        proposal.confirmation_status = 'superseded'
    conversation.revision += 1
    cancel_reminder(db, conversation)
    db.execute(text('DELETE FROM recovery_slots WHERE conversation_id=:id'), {'id': conversation.id})
    db.add(TimelineEvent(tenant_id=tenant_id, shipment_id=event.shipment_id, event_type='ownership_changed',
                         metadata_json={'conversation_id': conversation.id, 'owner': conversation.owner,
                                        'actor_id': user.id, 'previous_state': previous,
                                        'reason': (data or OwnershipRequest()).reason}))
    db.commit()
    return {'owner': conversation.owner, 'state': conversation.state}


@router.get('/api/v1/tenants/{tenant_id}/shipments/{shipment_id}/timeline')
def shipment_timeline(tenant_id: str, shipment_id: str, user: User = Depends(current_user),
                      db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    if not db.scalar(select(Shipment.id).where(Shipment.id == shipment_id, Shipment.tenant_id == tenant_id)):
        raise HTTPException(404, 'Shipment not found')
    events = db.scalars(select(TimelineEvent).where(
        TimelineEvent.tenant_id == tenant_id, TimelineEvent.shipment_id == shipment_id,
    ).order_by(TimelineEvent.created_at.desc(), TimelineEvent.id.desc()).limit(100)).all()
    return [{'type': event.event_type, 'at': event.created_at,
             'data': {k: v for k, v in event.metadata_json.items()
                      if k in {'operation_id', 'status', 'conversation_id', 'owner',
                               'actor_id', 'previous_state', 'reason'}}} for event in events]


@router.post('/api/v1/tenants/{tenant_id}/recovery/{event_id}/reattempt')
def propose_reattempt(tenant_id: str, event_id: str, attempt: Attempt,
                      user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    event = db.scalar(select(NDREvent).where(
        NDREvent.id == event_id, NDREvent.tenant_id == tenant_id,
    ).with_for_update())
    if event is None:
        raise HTTPException(404, 'NDR event not found')
    if blocked(db, tenant_id, event.shipment_id):
        raise HTTPException(409, 'Contact opted out')
    policy = shipment_policy(db, tenant_id, event.shipment_id)
    if 'reattempt' not in policy.actions:
        raise HTTPException(409, 'This brand does not offer delivery rescheduling')
    today = datetime.now(INDIA_TIME).date()
    if not today <= attempt.date <= today + timedelta(days=3) or attempt.date.weekday() == 6:
        raise HTTPException(422, 'Delivery date is outside the allowed window')
    conversation = db.scalar(select(Conversation).where(
        Conversation.ndr_event_id == event_id, Conversation.tenant_id == tenant_id,
    ).with_for_update())
    if conversation is None:
        conversation = Conversation(tenant_id=tenant_id, ndr_event_id=event_id, state='CONTACTED',
                                    language=policy.language(db.scalar(select(Shipment.preferred_language).where(
                                        Shipment.id == event.shipment_id))))
        db.add(conversation)
        db.flush()
    if conversation.state not in {'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'}:
        raise HTTPException(409, 'Conversation cannot accept a proposal')
    existing = db.scalar(select(Proposal).where(
        Proposal.conversation_id == conversation.id, Proposal.revision == conversation.revision,
        Proposal.confirmation_status == 'confirmed',
    ))
    if existing:
        raise HTTPException(409, 'Confirmed proposal already exists')
    if conversation.state != 'AWAITING_CONFIRMATION':
        conversation.state = transition(conversation.state, 'AWAITING_CONFIRMATION')
    conversation.revision += 1
    token = token_urlsafe(32)
    conversation.customer_token_hash = sha256(token.encode()).hexdigest()
    conversation.customer_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=24)
    proposal = Proposal(tenant_id=tenant_id, conversation_id=conversation.id,
                        revision=conversation.revision, action='reattempt',
                        payload=attempt.model_dump(mode='json'))
    db.add(proposal)
    if not db.scalar(select(Message.id).where(
        Message.tenant_id == tenant_id, Message.conversation_id == conversation.id,
        Message.actor == 'agent', Message.channel.in_(('chat', 'simulator')),
    ).limit(1)):
        from app.recovery_copy import opening
        db.add(Message(tenant_id=tenant_id, conversation_id=conversation.id, actor='agent',
                       channel='chat', protected_text=opening(event.reason, conversation.language, policy.tone)))
    if not db.scalar(select(Job.id).where(
        Job.tenant_id == tenant_id, Job.idempotency_key == f'reminder:{conversation.id}',
    )):
        db.add(Job(tenant_id=tenant_id, kind='recovery_reminder',
                   idempotency_key=f'reminder:{conversation.id}',
                   payload={'conversation_id': conversation.id},
                   due_at=datetime.now(timezone.utc) + timedelta(minutes=settings().recovery_reminder_minutes)))
    db.commit()
    return {'conversation_id': conversation.id, 'proposal_id': proposal.id, 'customer_token': token,
            'chat_path': f'/recovery?conversation={conversation.id}#token={token}'}


@router.get('/api/v1/customer/recovery/{conversation_id}')
def customer_proposal(conversation_id: str, credentials=Depends(bearer),
                      db: Session = Depends(get_db)):
    digest = sha256(credentials.credentials.encode()).hexdigest()
    conversation = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id, Conversation.customer_token_hash == digest,
        Conversation.customer_token_expires_at > datetime.now(timezone.utc),
    ))
    if conversation is None:
        raise HTTPException(404, 'Conversation not found')
    rows = db.scalars(select(Message).where(
        Message.tenant_id == conversation.tenant_id, Message.conversation_id == conversation.id,
        Message.channel.in_(('chat', 'voice', 'simulator')),
    ).order_by(Message.created_at.desc(), Message.id.desc()).limit(50)).all()
    history = [{'id': row.id, 'actor': row.actor, 'channel': row.channel,
                'text': row.protected_text if row.actor in {'agent', 'operator'} else {
                    'STOP_CONTACT': 'Opted out',
                    'CONFIRMED': 'Confirmed the proposed slot',
                }.get(row.protected_text, 'Reply received')} for row in reversed(rows)]
    proposal = db.scalar(select(Proposal).where(
        Proposal.conversation_id == conversation.id, Proposal.tenant_id == conversation.tenant_id,
        Proposal.revision == conversation.revision, Proposal.confirmation_status.in_(('pending', 'confirmed')),
    ))
    if proposal is None:
        return {'proposal_id': None, 'action': None, 'offer': None, 'date': None, 'slot': None,
                'state': conversation.state, 'language': conversation.language, 'confirmation_status': 'none', 'history': history, 'operation': None}
    from app.evaluator import offer_text

    if proposal.action == 'reattempt':
        status = db.scalar(text("""SELECT status FROM tms_reattempts
            WHERE tenant_id=:tenant AND operation_id=CAST(:id AS uuid)"""),
            {'tenant': conversation.tenant_id, 'id': proposal.id})
    else:
        status = db.scalar(select(TMSOperation.status).where(
            TMSOperation.tenant_id == conversation.tenant_id, TMSOperation.proposal_id == proposal.id))
    return {'proposal_id': proposal.id, 'action': proposal.action,
            'offer': offer_text(proposal, conversation.language) if proposal.confirmation_status == 'pending' else None,
            'date': proposal.payload.get('date'), 'slot': proposal.payload.get('slot'),
            'state': conversation.state, 'language': conversation.language,
            'confirmation_status': proposal.confirmation_status,
            'history': history, 'operation': status}


@router.post('/api/v1/customer/recovery/{conversation_id}/messages')
async def customer_turn(conversation_id: str, data: Turn,
                        credentials=Depends(bearer),
                        db: Session = Depends(get_db)):
    # Never await while the conversation lock is held: another request waiting for it would stop the event loop.
    conversation, event = customer_episode(db, conversation_id, credentials.credentials)
    if courier_linked(conversation.tenant_id):
        key = settings().tms_api_key.get_secret_value()
    elif is_demo(db, conversation.tenant_id):
        key = DemoKey(conversation.tenant_id)
    else:
        return process_turn(db, conversation, event, data)
    from app.evaluator import record_reply, recover_turn

    def pending():
        return db.scalar(select(Proposal).where(
            Proposal.conversation_id == conversation.id, Proposal.tenant_id == conversation.tenant_id,
            Proposal.revision == conversation.revision, Proposal.confirmation_status == 'pending'))

    shipment = db.scalar(select(Shipment).where(
        Shipment.id == event.shipment_id, Shipment.tenant_id == conversation.tenant_id))
    current = pending()
    result = await recover_turn(db, conversation, event, shipment, key, data.text,
                                channel='chat', confirmable=bool(current and current.id == str(data.proposal_id)))
    if not result.recorded:
        record_reply(db, conversation, result.reply, 'chat')
    db.commit()
    offer = pending()
    return {'decision': result.decision, 'interpretation': {'language': conversation.language}, 'reply': result.reply,
            'verified': result.verified,
            'proposal': {'proposal_id': offer.id, 'action': offer.action,
                         **(offer.payload if offer.action == 'reattempt' else {})} if offer else None}


def customer_episode(db, conversation_id, token):
    digest = sha256(token.encode()).hexdigest()
    conversation = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id, Conversation.customer_token_hash == digest,
        Conversation.customer_token_expires_at > datetime.now(timezone.utc),
    ).with_for_update())
    if conversation is None:
        raise HTTPException(404, 'Conversation not found')
    event = db.scalar(select(NDREvent).where(
        NDREvent.id == conversation.ndr_event_id, NDREvent.tenant_id == conversation.tenant_id,
    ))
    if event is None:
        raise HTTPException(404, 'Conversation not found')
    return conversation, event


def authenticated_turn(db, conversation_id, token, data, *, channel='chat'):
    conversation, event = customer_episode(db, conversation_id, token)
    return process_turn(db, conversation, event, data, channel=channel)


def process_voice_turn(conversation_id: str, token: str, proposal_id: UUID | None,
                       transcript: str) -> str:
    with SessionLocal() as db:
        result = authenticated_turn(db, conversation_id, token, Turn(
            text=transcript, proposal_id=proposal_id,
        ), channel='voice')
    decision = result['decision']
    language = result.get('interpretation', {}).get('language', 'en')
    if decision == TurnDecision.STOP_CONTACT:
        return outcome('stop', language)
    if decision == TurnDecision.CONFIRMED:
        return {
            'hi': 'आपकी पुष्टि दर्ज हो गई है।',
            'hinglish': 'Aapki confirmation darj ho gayi hai.',
            'ta': 'உங்கள் உறுதிப்படுத்தல் பதிவு செய்யப்பட்டது.',
        }.get(language, 'Your confirmation has been recorded.')
    return result['reply'] or REPLIES[language][1]


def preferred_language(policy, conversation, text, interpretation):
    return policy.language(conversation.language if is_neutral(text) else interpretation.language)


def process_turn(db: Session, conversation: Conversation, event: NDREvent, data: Turn,
                 *, channel: str = 'chat', commit: bool = True, notify_courier: bool = True):
    """Apply the shared customer rules with the conversation row locked by the caller."""
    if blocked(db, conversation.tenant_id, event.shipment_id):
        return {'decision': 'STOP_CONTACT', 'interpretation': {'language': conversation.language}}
    cancel_reminder(db, conversation)
    proposal = db.scalar(select(Proposal).where(
        Proposal.id == str(data.proposal_id), Proposal.conversation_id == conversation.id,
        Proposal.tenant_id == conversation.tenant_id, Proposal.confirmation_status == 'pending',
    )) if data.proposal_id else None
    decision = decide_turn(data.text, state=conversation.state, current_revision=conversation.revision,
                           presented_revision=proposal.revision if proposal else None,
                           action=proposal.action if proposal else None)
    db.add(TimelineEvent(tenant_id=conversation.tenant_id, shipment_id=event.shipment_id,
                         event_type='customer_turn',
                         metadata_json={'conversation_id': conversation.id, 'status': decision.value}))
    if conversation.owner == 'HUMAN' and decision != TurnDecision.STOP_CONTACT:
        interpretation = interpret(data.text)
        db.commit() if commit else db.flush()
        return {'decision': 'CONTINUE', 'interpretation': interpretation.model_dump(mode='json'),
                'reply': outcome('human_owned', conversation.language), 'proposal': None}
    policy = shipment_policy(db, conversation.tenant_id, event.shipment_id)
    local_policy = nonwrite_outcome(data.text) if decision == TurnDecision.CONTINUE else None
    if decision == TurnDecision.CONTINUE and is_rejection(data.text) and db.scalar(select(Proposal.id).where(
            Proposal.tenant_id == conversation.tenant_id, Proposal.conversation_id == conversation.id,
            Proposal.revision == conversation.revision, Proposal.confirmation_status == 'pending')):
        local_policy = 'declined'
    if local_policy:
        interpretation = interpret(data.text)
        draft_address = None
        conversation.language = preferred_language(policy, conversation, data.text, interpretation)
        if conversation.state in {'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'}:
            current = db.scalar(select(Proposal).where(
                Proposal.tenant_id == conversation.tenant_id, Proposal.conversation_id == conversation.id,
                Proposal.revision == conversation.revision,
                Proposal.confirmation_status.in_(('pending', 'collecting')),
            ))
            if current:
                if local_policy == 'declined' and current.action == 'address':
                    draft_address = draft_of(current) | {'offered': True}
                current.confirmation_status = 'superseded'
                conversation.revision += 1
            if local_policy == 'human_request':
                db.add(TimelineEvent(tenant_id=conversation.tenant_id, shipment_id=event.shipment_id,
                                     event_type='human_requested', metadata_json={'conversation_id': conversation.id}))
            if local_policy == 'close_politely':
                conversation.state = transition(conversation.state, 'NEEDS_REVIEW')
            elif conversation.state == 'AWAITING_CONFIRMATION' and current:
                conversation.state = transition(conversation.state, 'COLLECTING')
        db.execute(text('DELETE FROM recovery_slots WHERE conversation_id=:id'), {'id': conversation.id})
        reply = outcome('address_rejected' if draft_address else local_policy, conversation.language)
        if draft_address:
            # The refused offer can no longer be confirmed. What the customer said about the address is kept.
            db.add(Proposal(tenant_id=conversation.tenant_id, conversation_id=conversation.id, revision=conversation.revision,
                            action='address', confirmation_status='collecting', payload={'draft': draft_address}))
        if local_policy != 'declined':
            db.add(Outcome(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                           resolution=local_policy, verification='local_policy'))
        db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                       actor='customer', channel=channel, protected_text=local_policy))
        if channel != 'evaluator':
            db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                           actor='agent', channel=channel, protected_text=reply))
        db.commit() if commit else db.flush()
        return {'decision': decision.value, 'interpretation': interpretation.model_dump(mode='json'),
                'reply': reply, 'proposal': None}
    if decision == TurnDecision.STOP_CONTACT:
        db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:shipment))'), {'shipment': event.shipment_id})
        db.execute(insert(OptOut).values(
            tenant_id=conversation.tenant_id, customer_ref=event.shipment_id, scope='shipment',
        ).on_conflict_do_nothing(index_elements=['tenant_id', 'customer_ref', 'scope']))
        if notify_courier:
            queue_opt_out(db, conversation, event.shipment_id)
        conversation.state = 'OPTED_OUT'
        db.add(TimelineEvent(tenant_id=conversation.tenant_id, shipment_id=event.shipment_id,
                             event_type='opt_out', metadata_json={'conversation_id': conversation.id}))
    elif decision == TurnDecision.CONFIRMED:
        proposal.confirmation_status = 'confirmed'
    draft = db.execute(text("""SELECT delivery_date, slot FROM recovery_slots
        WHERE conversation_id=:id"""), {'id': conversation.id}).one_or_none()
    interpretation = interpret(data.text, collecting_slot=(
        conversation.state == 'COLLECTING' and draft is not None))
    conversation.language = preferred_language(policy, conversation, data.text, interpretation)
    next_proposal = None
    reply = None
    if (decision == TurnDecision.CONTINUE and interpretation.primary == Intent.REATTEMPT
            and 'reattempt' in policy.actions):
        confirm, reply = REPLIES[conversation.language]
        active = db.scalar(select(Proposal).where(
            Proposal.tenant_id == conversation.tenant_id, Proposal.conversation_id == conversation.id,
            Proposal.revision == conversation.revision,
        ))
        today = datetime.now(INDIA_TIME).date()
        corrected = active.payload if active and active.action == 'reattempt' else None
        if (conversation.state in {'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'}
                and active and active.confirmation_status == 'pending'
                and not interpretation.secondary):
            # A correction supersedes the offer even when details are still missing.
            active.confirmation_status = 'superseded'
            conversation.revision += 1
            if conversation.state == 'AWAITING_CONFIRMATION':
                conversation.state = transition(conversation.state, 'COLLECTING')
        elif active is not None:
            active = None
            reply = None
        if reply and conversation.state in {'CONTACTED', 'COLLECTING'} and not interpretation.needs_clarification:
            named = resolve_day(today, weekday=interpretation.weekday, day_month=interpretation.day_month)
            requested = (today + timedelta(days=interpretation.day_offset) if interpretation.day_offset is not None
                         else named or (draft.delivery_date if draft else None))
            slot = interpretation.slot or (draft.slot if draft else None)
            if corrected and (requested or slot) and not draft:
                # "Yes, but in the evening" keeps the offered day and asks for confirmation again.
                requested = requested or datetime.strptime(corrected['date'], '%Y-%m-%d').date()
                slot = slot or corrected['slot']
            if requested and (requested.weekday() == 6 or not today <= requested <= today + timedelta(days=3)):
                requested, reply = None, outcome('outside_window', conversation.language)
            if requested and slot:
                attempt = Attempt(date=requested, slot=slot)
                db.execute(text('DELETE FROM recovery_slots WHERE conversation_id=:id'), {'id': conversation.id})
                conversation.state = transition(conversation.state, 'AWAITING_CONFIRMATION')
                next_proposal = Proposal(
                    tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                    revision=conversation.revision, action='reattempt',
                    payload=attempt.model_dump(mode='json'),
                )
                db.add(next_proposal)
                db.flush()
                slot = SLOT_NAMES.get(conversation.language, {}).get(attempt.slot, attempt.slot)
                reply = confirm.format(date=attempt.date.isoformat(), slot=slot)
            else:
                if conversation.state == 'CONTACTED':
                    conversation.state = transition(conversation.state, 'COLLECTING')
                db.execute(text("""INSERT INTO recovery_slots(conversation_id,delivery_date,slot)
                    VALUES (:id,:day,:slot) ON CONFLICT (conversation_id) DO UPDATE SET
                    delivery_date=excluded.delivery_date, slot=excluded.slot"""),
                    {'id': conversation.id, 'day': requested, 'slot': slot})
    elif decision == TurnDecision.STOP_CONTACT or interpretation.primary not in {Intent.UNKNOWN, Intent.REATTEMPT}:
        if draft:
            db.execute(text('DELETE FROM recovery_slots WHERE conversation_id=:id'), {'id': conversation.id})
    db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                   actor='customer', channel=channel, protected_text=decision.value))
    if channel in {'chat', 'voice', 'telegram'} and reply:
        db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                       actor='agent', channel=channel, protected_text=reply))
    db.commit() if commit else db.flush()
    return {'decision': decision.value, 'interpretation': interpretation.model_dump(mode='json'),
            'reply': reply, 'proposal': (
                {'proposal_id': next_proposal.id, **next_proposal.payload} if next_proposal else None
            )}
