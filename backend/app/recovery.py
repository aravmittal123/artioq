"""Persistent customer recovery turns and operator-created proposals."""
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import SessionLocal, get_db
from app.config import settings
from app.demo_courier import WEB_TEST_EVENT, DemoKey, is_demo
from app.address_dialogue import FIELDS, draft_of, missing_parts
from app.brand_policy import shipment_policy
from app.models import Conversation, Job, Message, NDREvent, OptOut, Outcome, Proposal, Shipment, TimelineEvent, TMSOperation, User
from app.evaluator_actions import address_turn
from app.recovery_copy import OUTCOMES, address_question, answer, outcome
from app.recovery_intent import Intent, has_words, interpret, says_language
from app.recovery_language import has_unread_number, is_agreement, is_neutral, is_rejection, resolve_day, simplify, states_clock_time
from app.recovery_policy import TurnDecision, decide_turn, nonwrite_outcome
from app.recovery_talk import ask, is_away, is_conditional, is_far, is_question, remark, withdraws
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
LONG_NUMBER = re.compile(r'\+?\d(?:[ -]?\d){9,}')
THAT_OFFER = re.compile(unicodedata.normalize('NFKC', r"^(?:no,? )?(?:i )?(?:don't|do not|dont) want that\b|^(?:nahi )?(?:aisa|waisa|woh|vaisa) (?:nahi|nahin) chahiye|^(?:nahi|nahin) chahiye (?:aisa|waisa|woh)"
                                                    r'|^(?:नहीं )?(?:ऐसा|वैसा|वह|वो) नहीं चाहिए|^नहीं चाहिए (?:ऐसा|वैसा|वह|वो)|^(?:அப்படி|அது) (?:வேண்டாம்|வேணாம்)'))
OPEN_STATES = frozenset(('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'))
SLOT_ENDS = {'morning': 12, 'afternoon': 17, 'evening': 24}  # The hour in India when each part of the day is over.


class Turn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    proposal_id: UUID | None = None
    message_id: UUID | None = None  # Made by the sender's browser, so the same message sent again is recognised.


class OwnershipRequest(BaseModel):
    reason: Literal['operator_review', 'customer_request', 'resolution_check'] = 'operator_review'


def cancel_reminder(db, conversation):
    db.execute(update(Job).where(
        Job.tenant_id == conversation.tenant_id,
        Job.idempotency_key == f'reminder:{conversation.id}',
        Job.status.in_(('pending', 'running')),
    ).values(status='cancelled', lease_until=None))


def queue_reminder(db, conversation):
    """Record one reminder after the normal wait. A customer reply cancels it."""
    key = f'reminder:{conversation.id}'
    if not db.scalar(select(Job.id).where(Job.tenant_id == conversation.tenant_id, Job.idempotency_key == key)):
        db.add(Job(tenant_id=conversation.tenant_id, kind='recovery_reminder', idempotency_key=key,
                   payload={'conversation_id': conversation.id},
                   due_at=datetime.now(timezone.utc) + timedelta(minutes=settings().recovery_reminder_minutes)))


def slot_passed(day, slot):
    """Whether this part of today is already over."""
    now = datetime.now(INDIA_TIME)
    return day == now.date() and now.hour >= SLOT_ENDS[slot]


def offer_text(proposal, language):
    if proposal.action == 'reattempt':
        slot = proposal.payload['slot']
        return REPLIES[language][0].format(date=proposal.payload['date'], slot=SLOT_NAMES.get(language, {}).get(slot, slot))
    if proposal.action == 'address':
        desired = proposal.payload['desired']
        return (outcome('address_prompt', language) + ', '.join(desired[key] for key in FIELDS if desired[key])
                + outcome('address_confirm_instruction', language))
    return outcome('confirm_prepaid' if proposal.action == 'payment-mode' else 'confirm_return', language)


def courier_status(db, proposal):
    """What the write ledger says about a confirmed change. None means that nothing was reserved yet."""
    if proposal.action == 'reattempt':
        return db.scalar(text("""SELECT status FROM tms_reattempts
            WHERE tenant_id=:tenant AND operation_id=CAST(:id AS uuid)"""), {'tenant': proposal.tenant_id, 'id': proposal.id})
    return db.scalar(select(TMSOperation.status).where(
        TMSOperation.tenant_id == proposal.tenant_id, TMSOperation.proposal_id == proposal.id))


def received_id(conversation, message_id):
    """The stored ID of a customer message. It includes the conversation, so one chat can never name another's message."""
    return str(uuid5(UUID(conversation.id), str(message_id)))


def already_received(db, conversation, message_id):
    """Whether this exact message was taken before. The caller holds the conversation lock."""
    return message_id is not None and db.get(Message, received_id(conversation, message_id)) is not None


def answers_current_offer(db, conversation, proposal_id):
    """A yes counts only for the offer that was on the customer's screen when they wrote it."""
    current = current_proposal(db, conversation)
    return current is not None and current.id == str(proposal_id)


def is_web_test(db, tenant_id, shipment_id):
    return db.scalar(select(TimelineEvent.id).where(
        TimelineEvent.tenant_id == tenant_id, TimelineEvent.shipment_id == shipment_id,
        TimelineEvent.event_type == WEB_TEST_EVENT).limit(1)) is not None


def courier_kind(db, tenant_id):
    """Which courier a verified change was read from: the real Dellivery sandbox or the simulated one."""
    return 'sandbox' if courier_linked(tenant_id) else 'simulated' if is_demo(db, tenant_id) else None


def current_proposal(db, conversation):
    return db.scalar(select(Proposal).where(
        Proposal.tenant_id == conversation.tenant_id, Proposal.conversation_id == conversation.id,
        Proposal.revision == conversation.revision))


def withdraw(db, conversation, proposal):
    """Make the offer the customer moved away from impossible to confirm."""
    if proposal and proposal.confirmation_status != 'superseded':
        proposal.confirmation_status = 'superseded'
        conversation.revision += 1
    if conversation.state == 'AWAITING_CONFIRMATION':
        conversation.state = transition(conversation.state, 'COLLECTING')


def flag_for_person(db, conversation, event):
    """Show the conversation to the delivery team once, without stopping the automated help."""
    if not flagged(db, conversation, event):
        db.add(TimelineEvent(tenant_id=conversation.tenant_id, shipment_id=event.shipment_id,
                             event_type='human_requested', metadata_json={'conversation_id': conversation.id}))


def flagged(db, conversation, event):
    return any(item.get('conversation_id') == conversation.id for item in db.scalars(select(TimelineEvent.metadata_json).where(
        TimelineEvent.tenant_id == conversation.tenant_id, TimelineEvent.shipment_id == event.shipment_id,
        TimelineEvent.event_type == 'human_requested')))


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
    queue_reminder(db, conversation)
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
    shipment_id = db.scalar(select(NDREvent.shipment_id).where(NDREvent.id == conversation.ndr_event_id))
    test = is_web_test(db, conversation.tenant_id, shipment_id)
    # A test parcel has no real customer, so its words are kept and shown.
    history = [{'id': row.id, 'actor': row.actor, 'channel': row.channel, 'at': row.created_at,
                'text': row.protected_text if row.actor in {'agent', 'operator'} else {
                    'STOP_CONTACT': 'Opted out',
                    'CONFIRMED': 'Confirmed the proposed change',
                    'CONTINUE': 'Reply received',
                }.get(row.protected_text, row.protected_text if test else 'Reply received')} for row in reversed(rows)]
    shared = {'state': conversation.state, 'owner': conversation.owner, 'language': conversation.language, 'history': history,
              'test': test, 'courier': courier_kind(db, conversation.tenant_id)}
    proposal = db.scalar(select(Proposal).where(
        Proposal.conversation_id == conversation.id, Proposal.tenant_id == conversation.tenant_id,
        Proposal.revision == conversation.revision, Proposal.confirmation_status.in_(('pending', 'confirmed')),
    ))
    if proposal is None:
        return {**shared, 'proposal_id': None, 'action': None, 'offer': None, 'date': None, 'slot': None,
                'confirmation_status': 'none', 'operation': None}
    status = courier_status(db, proposal)
    return {**shared, 'proposal_id': proposal.id, 'action': proposal.action,
            'offer': offer_text(proposal, conversation.language) if proposal.confirmation_status == 'pending' else None,
            'date': proposal.payload.get('date'), 'slot': proposal.payload.get('slot'),
            'confirmation_status': proposal.confirmation_status, 'operation': status}


@router.post('/api/v1/customer/recovery/{conversation_id}/messages')
async def customer_turn(conversation_id: str, data: Turn,
                        credentials=Depends(bearer),
                        db: Session = Depends(get_db)):
    # Never await while the conversation lock is held: another request waiting for it would stop the event loop.
    conversation, event = customer_episode(db, conversation_id, credentials.credentials)
    if already_received(db, conversation, data.message_id):
        return {'decision': 'DUPLICATE', 'interpretation': {'language': conversation.language}, 'reply': None,
                'verified': False, 'proposal': None}
    if courier_linked(conversation.tenant_id):
        key = settings().tms_api_key.get_secret_value()
    elif is_demo(db, conversation.tenant_id):
        key = DemoKey(conversation.tenant_id)
    else:
        return process_turn(db, conversation, event, data)
    from app.evaluator import finish_turn, newest_at, recover_turn

    def pending():
        return db.scalar(select(Proposal).where(
            Proposal.conversation_id == conversation.id, Proposal.tenant_id == conversation.tenant_id,
            Proposal.revision == conversation.revision, Proposal.confirmation_status == 'pending'))

    shipment = db.scalar(select(Shipment).where(
        Shipment.id == event.shipment_id, Shipment.tenant_id == conversation.tenant_id))
    since, stopped = newest_at(db, conversation), conversation.state == 'OPTED_OUT'
    result = await recover_turn(db, conversation, event, shipment, key, data.text, channel='chat',
                                confirmable=answers_current_offer(db, conversation, data.proposal_id), message_id=data.message_id)
    words = LONG_NUMBER.sub('•••', data.text.strip()) if is_web_test(db, conversation.tenant_id, shipment.id) else None
    if not stopped:
        finish_turn(db, conversation, result, 'chat', since, words)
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
    # "House 3 Station Road" looks English, but it does not mean that the customer changed language.
    unclear = is_neutral(text) or interpretation.language == 'en' and not says_language(text)
    return policy.language(conversation.language if unclear else interpretation.language)


def next_step(db, conversation, current, event):
    """Bring the customer back to where the conversation was."""
    language = conversation.language
    if conversation.state not in OPEN_STATES:
        return ''
    if current and current.confirmation_status == 'pending':
        return offer_text(current, language)
    if current and current.confirmation_status == 'confirmed':
        return ''
    if current and current.confirmation_status == 'collecting':
        draft = draft_of(current)
        missing = missing_parts(draft)
        return (address_question(missing, language, moved=True) if draft['moved'] and missing else outcome('address_fields', language))
    slots = db.execute(text('SELECT delivery_date, slot FROM recovery_slots WHERE conversation_id=:id'), {'id': conversation.id}).one_or_none()
    if slots and slots.delivery_date and not slots.slot:
        return outcome('ask_time', language).format(date=slots.delivery_date.isoformat())
    return outcome('address_fields' if event.reason == 'ADDRESS_ISSUE' else 'ask_slot', language)


def without_request(db, conversation, event, message, interpretation, current):
    """Answer a turn that asks for no delivery change. Returns the reply, or None when the turn is a request.

    A question leaves the offer as it was and repeats it. An objection withdraws it.
    """
    language = conversation.language
    pending = current if current and current.confirmation_status == 'pending' else None

    def then(reply):
        return ' '.join(part for part in (reply, next_step(db, conversation, current, event)) if part)

    if is_agreement(message, current.action if current else None):
        return None
    if pending and pending.action != 'rto' and THAT_OFFER.search(simplify(message)) and not has_words(simplify(message)):
        withdraw(db, conversation, pending)  # "I don't want that" is about this offer, not about the parcel.
        return outcome('address_rejected' if pending.action == 'address' else 'declined', language)
    kind, rest = ask(message)
    if kind == 'options' and interpretation.slot and (
            interpretation.day_offset is not None or interpretation.weekday is not None or interpretation.day_month):
        kind = None  # "Can you come in three days, in the morning?" is a request.
    if kind:
        if rest and (interpret(rest).primary != Intent.UNKNOWN or any(char.isdigit() for char in rest)):
            return None
        reply = answer(kind, language, reason=event.reason, today=datetime.now(INDIA_TIME).date())
        return then(reply) if kind != 'options' or pending else reply
    requested = interpretation.primary != Intent.UNKNOWN
    if current and current.confirmation_status == 'confirmed' or conversation.state in {'RESOLVED', 'EXECUTING', 'VERIFYING'}:
        status = courier_status(db, current) if current else None
        if not requested and not address_turn(message):
            return outcome('nothing_more', language)
        if status == 'rejected':
            withdraw(db, conversation, current)  # The courier never applied it, so the customer may ask for something else.
            return None
        flag_for_person(db, conversation, event)
        return outcome('change_after_done' if conversation.state == 'RESOLVED' else 'change_while_checking', language)
    if requested and not (interpretation.primary == Intent.REATTEMPT and is_far(message) and interpretation.day_offset is None
                          and interpretation.day_month is None):
        return None
    about = remark(message)
    if about == 'wrong_party':
        withdraw(db, conversation, current)
        flag_for_person(db, conversation, event)
        return outcome('wrong_party', language)
    if about:
        return then(outcome('other_parcel', language))
    on_address = bool(current and current.action == 'address')
    turn = address_turn(message, proposal=current if on_address else None)
    # Away from an address, "don't confirm" is an objection and "I am out for 5 days" is an absence, not a place.
    if turn and (on_address or not is_away(message) and (turn.given or turn.moved or not pending)):
        return None
    if is_away(message):
        withdraw(db, conversation, current)
        if is_far(message):
            flag_for_person(db, conversation, event)
        return outcome('away', language)
    if is_far(message):
        withdraw(db, conversation, current)
        return outcome('outside_window', language)
    if pending and not on_address and has_words(simplify(message)) and '?' not in message:
        withdraw(db, conversation, current)  # A time that was not understood may be a correction, so the old offer must not stand.
        return outcome('declined', language)
    if is_question(message):
        return then(outcome('unknown_question', language))
    if pending and is_conditional(message):
        return then(outcome('condition', language))
    if pending and not on_address and withdraws(message):
        withdraw(db, conversation, current)
        return outcome('declined', language)
    return None


def stored_reply(reply):
    """Keep addresses and payment links out of the message history."""
    if any(label in reply for label in OUTCOMES['address_prompt'].values()):
        return 'Address proposal presented'
    if any(label in reply for label in OUTCOMES['payment_link'].values()):
        return 'Prepaid request verified; payment link returned'
    return reply


def customer_message(conversation, data, channel, decision):
    """The record of one customer turn. It keeps the decision, not the words."""
    known = {'id': received_id(conversation, data.message_id)} if data.message_id else {}
    return Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id, actor='customer', channel=channel,
                   protected_text=decision, **known)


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
        db.add(customer_message(conversation, data, channel, decision.value))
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
        db.add(customer_message(conversation, data, channel, local_policy))
        if channel != 'evaluator':
            db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                           actor='agent', channel=channel, protected_text=reply))
        db.commit() if commit else db.flush()
        return {'decision': decision.value, 'interpretation': interpretation.model_dump(mode='json'),
                'reply': reply, 'proposal': None}
    if decision == TurnDecision.CONTINUE:
        interpretation = interpret(data.text)
        conversation.language = preferred_language(policy, conversation, data.text, interpretation)
        current = current_proposal(db, conversation)
        reply = without_request(db, conversation, event, data.text, interpretation, current)
        if reply:
            if current is None or current.confirmation_status == 'superseded':
                db.execute(text('DELETE FROM recovery_slots WHERE conversation_id=:id AND :withdrawn'),
                           {'id': conversation.id, 'withdrawn': current is not None})
            db.add(customer_message(conversation, data, channel, decision.value))
            if channel != 'evaluator':
                db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                               actor='agent', channel=channel, protected_text=stored_reply(reply)))
            db.commit() if commit else db.flush()
            return {'decision': decision.value, 'interpretation': interpretation.model_dump(mode='json'), 'reply': reply, 'proposal': None}
        if (conversation.state == 'NEEDS_REVIEW' and conversation.owner == 'AI' and channel != 'voice'
                and (interpretation.primary != Intent.UNKNOWN or address_turn(data.text)) and db.scalar(select(Outcome.id).where(
                    Outcome.tenant_id == conversation.tenant_id, Outcome.conversation_id == conversation.id,
                    Outcome.resolution == 'close_politely').limit(1))):
            conversation.state = transition(conversation.state, 'COLLECTING')  # An angry customer who now asks for something gets it.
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
        _, reply = REPLIES[conversation.language]
        active = current_proposal(db, conversation)
        today = datetime.now(INDIA_TIME).date()
        corrected = active.payload if active and active.action == 'reattempt' else None
        note = ''
        if (conversation.state in OPEN_STATES and active and active.confirmation_status in {'pending', 'collecting'}
                and not interpretation.secondary):
            # A correction supersedes the offer even when details are still missing.
            if active.action == 'address' and draft_of(active)['given']:
                note = outcome('address_not_saved', conversation.language)
            active.confirmation_status = 'superseded'
            conversation.revision += 1
            if conversation.state == 'AWAITING_CONFIRMATION':
                conversation.state = transition(conversation.state, 'COLLECTING')
        elif active is not None and active.confirmation_status != 'superseded':
            active = None
            reply = None
        if reply and conversation.state in {'CONTACTED', 'COLLECTING'} and not interpretation.secondary:
            if states_clock_time(data.text):
                note += outcome('slot_only', conversation.language)
            named = resolve_day(today, weekday=interpretation.weekday, day_month=interpretation.day_month)
            requested = (today + timedelta(days=interpretation.day_offset) if interpretation.day_offset is not None
                         else named or (draft.delivery_date if draft else None))
            slot = interpretation.slot or (draft.slot if draft else None)
            if corrected and (requested or slot) and not draft and (requested or not has_unread_number(data.text)):
                # "Yes, but in the evening" keeps the offered day and asks for confirmation again.
                requested = requested or datetime.strptime(corrected['date'], '%Y-%m-%d').date()
                slot = slot or corrected['slot']
            if requested and (requested.weekday() == 6 or not today <= requested <= today + timedelta(days=3)):
                requested, reply = None, outcome('outside_window', conversation.language)
            elif requested and slot and slot_passed(requested, slot):
                slot, reply = None, outcome('slot_passed', conversation.language)
            elif requested and not slot:
                reply = outcome('ask_time', conversation.language).format(date=requested.isoformat())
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
                reply = offer_text(next_proposal, conversation.language)
            else:
                if conversation.state == 'CONTACTED':
                    conversation.state = transition(conversation.state, 'COLLECTING')
                db.execute(text("""INSERT INTO recovery_slots(conversation_id,delivery_date,slot)
                    VALUES (:id,:day,:slot) ON CONFLICT (conversation_id) DO UPDATE SET
                    delivery_date=excluded.delivery_date, slot=excluded.slot"""),
                    {'id': conversation.id, 'day': requested, 'slot': slot})
            reply = note + reply
    elif decision == TurnDecision.STOP_CONTACT or interpretation.primary not in {Intent.UNKNOWN, Intent.REATTEMPT}:
        if draft:
            db.execute(text('DELETE FROM recovery_slots WHERE conversation_id=:id'), {'id': conversation.id})
    db.add(customer_message(conversation, data, channel, decision.value))
    if channel in {'chat', 'voice', 'telegram'} and reply:
        db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                       actor='agent', channel=channel, protected_text=reply))
    db.commit() if commit else db.flush()
    return {'decision': decision.value, 'interpretation': interpretation.model_dump(mode='json'),
            'reply': reply, 'proposal': (
                {'proposal_id': next_proposal.id, **next_proposal.payload} if next_proposal else None
            )}
