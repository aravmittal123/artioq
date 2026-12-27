"""Competition evaluator contract backed by the shared recovery state machine."""
import asyncio
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.address_dialogue import advance, draft_of, empty_draft, missing_parts
from app.config import settings
from app.courier_opt_out import notify_courier
from app.db import get_db
from app.demo_courier import DemoKey, demo_gateway
from app.eval_credentials import credential_cipher
from app.evaluator_actions import FIELDS, address_turn, execute, prepare, requested_action
from app.brand_policy import shipment_policy
from app.models import Brand, Conversation, Message, NDREvent, Proposal, Shipment, Tenant
from app.nvidia import NvidiaProvider, suggest_address_part, suggest_clarification
from app.console_health import observe
from app.recovery import (INDIA_TIME, OPEN_STATES, Turn, blocked, current_proposal, flag_for_person, offer_text, process_turn,
                          slot_passed, stored_reply, withdraw)
from app.recovery_intent import Intent, Interpretation
from app.recovery_copy import OUTCOMES, address_question, opening as local_opening, outcome
from app.recovery_language import is_agreement
from app.recovery_policy import TurnDecision, decide_turn
from app.state import transition
from app.tms import Attempt, Gateway, TMSError
from app.tms_sync import PostgresBudget
from app.web_security import Throttle
from app.tms_writes import reconcile_reattempt, submit_reattempt

router = APIRouter(prefix='/api/eval')
OPENINGS = {
    'CUSTOMER_NOT_REACHABLE': 'We couldn’t reach you during delivery. What day and time would work for another attempt?',
    'ADDRESS_ISSUE': 'The courier couldn’t locate the delivery address. Would you like help with the address or another delivery attempt?',
    'FUTURE_DELIVERY_REQUESTED': 'You requested a later delivery. What day and time would work for you?',
    'CUSTOMER_REFUSED': 'The courier marked the parcel as refused. Would you like another delivery attempt or help from the delivery team?',
    'COD_NOT_READY': 'The courier couldn’t collect payment on delivery. Would you like another delivery slot or help with payment options?',
}
VERIFIED = {
    'en': 'The courier confirmed the new delivery slot.',
    'hi': 'कूरियर ने नई डिलीवरी का समय पक्का कर दिया है।',
    'hinglish': 'Courier ne naya delivery slot confirm kar diya hai.',
    'ta': 'புதிய டெலிவரி நேரத்தைக் கூரியர் உறுதி செய்துள்ளார்.',
}


class CreateEvaluation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    awb: str = Field(pattern=r'^[A-Za-z0-9_-]{1,100}$')
    tms_api_key: Annotated[SecretStr, Field(min_length=1, max_length=1024)]


class EvaluationTurn(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=2000)


class Reply(BaseModel):
    text: str


class Replies(BaseModel):
    messages: list[Reply]


class Started(Replies):
    conversation_id: UUID


def credential_store() -> Fernet:
    config = settings()
    if not config.enable_eval_api:
        raise HTTPException(404, 'Evaluator disabled')
    try:
        return credential_cipher()
    except ValueError:
        raise HTTPException(503, 'Evaluator credential storage unavailable') from None


def gateway_for(key: str | DemoKey) -> Gateway:
    if isinstance(key, DemoKey):
        return demo_gateway(key)
    return Gateway(key, PostgresBudget(key, settings().app_secret_key))


# Above the courier's own 30 requests a minute for each key, so it only stops floods.
new_sessions = Throttle(limit=120, seconds=60)


@router.post('/conversations', response_model=Started)
def create_evaluation(data: CreateEvaluation, store: Fernet = Depends(credential_store),
                      db: Session = Depends(get_db)):
    # Plain routes run in a worker thread, so a slow database does not stop every other request.
    if new_sessions.blocked('all'):
        raise HTTPException(429, 'Too many new conversations. Try again in a minute.')
    new_sessions.hit('all')
    key = data.tms_api_key.get_secret_value()
    if not key.isascii() or any(not 33 <= ord(char) <= 126 for char in key):
        raise HTTPException(422, 'Invalid evaluator credentials')

    async def load():
        async with gateway_for(key) as gateway:
            return await gateway.get_shipment(data.awb), await gateway.find_open_events(data.awb)

    try:
        shipment, events = asyncio.run(load())
    except TMSError as error:
        code = {'authentication': 401, 'authorization': 403, 'not_found': 404}.get(error.category, 503)
        raise HTTPException(code, 'Unable to load the sandbox shipment') from None
    if shipment.awb != data.awb or not events:
        raise HTTPException(404, 'Active NDR not found')
    if shipment.opted_out:
        raise HTTPException(409, 'Contact opted out')
    event = max(events, key=lambda item: (item.attempted_at, item.attempt_no, item.ndr_id))
    scope = PostgresBudget(key, settings().app_secret_key).scope
    db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:scope))'), {'scope': scope})
    params = {'scope': scope, 'event': event.ndr_id}
    previous = db.execute(text("""SELECT conversation_id, opening FROM eval_sessions
        WHERE credential_scope=:scope AND external_event_id=:event"""), params).one_or_none()
    if previous:
        return Started(conversation_id=previous.conversation_id, messages=[Reply(text=previous.opening)])
    tenant = Tenant(name='Evaluator session')
    db.add(tenant)
    db.flush()
    brand = Brand(tenant_id=tenant.id, name=event.brand)
    db.add(brand)
    db.flush()
    local_shipment = Shipment(tenant_id=tenant.id, brand_id=brand.id, awb=data.awb, status=shipment.status,
                              payment_mode=event.payment_mode, preferred_language=event.preferred_language)
    db.add(local_shipment)
    db.flush()
    ndr = NDREvent(tenant_id=tenant.id, shipment_id=local_shipment.id,
                   external_event_id=event.ndr_id, reason=event.reason_code,
                   attempt=event.attempt_no, occurred_at=event.attempted_at)
    db.add(ndr)
    db.flush()
    conversation = Conversation(tenant_id=tenant.id, ndr_event_id=ndr.id, state='CONTACTED',
                                language=event.preferred_language or 'en')
    db.add(conversation)
    db.flush()
    opening = (OPENINGS.get(event.reason_code, OPENINGS['CUSTOMER_NOT_REACHABLE']) if conversation.language == 'en'
               else local_opening(event.reason_code, conversation.language))
    sealed = store.encrypt(f'{conversation.id}\n{key}'.encode()).decode()
    db.execute(text("""INSERT INTO eval_sessions(conversation_id, credential_scope, external_event_id, sealed_key, opening)
        VALUES (:id,:scope,:event,:sealed,:opening)"""),
        {**params, 'id': conversation.id, 'sealed': sealed, 'opening': opening})
    db.add(Message(tenant_id=tenant.id, conversation_id=conversation.id, actor='agent',
                   channel='evaluator', protected_text=opening))
    db.commit()
    return Started(conversation_id=conversation.id, messages=[Reply(text=opening)])


@router.post('/conversations/{id}/messages', response_model=Replies)
def evaluation_message(id: UUID, data: EvaluationTurn, store: Fernet = Depends(credential_store),
                       db: Session = Depends(get_db)):
    session = db.execute(text('SELECT sealed_key FROM eval_sessions WHERE conversation_id=:id'),
                         {'id': str(id)}).one_or_none()
    conversation = db.scalar(select(Conversation).where(Conversation.id == str(id)).with_for_update()) if session else None
    if conversation is None:
        raise HTTPException(404, 'Evaluation conversation not found')
    event = db.scalar(select(NDREvent).where(
        NDREvent.id == conversation.ndr_event_id, NDREvent.tenant_id == conversation.tenant_id))
    shipment = db.scalar(select(Shipment).where(
        Shipment.id == event.shipment_id, Shipment.tenant_id == conversation.tenant_id)) if event else None
    if shipment is None:
        raise HTTPException(404, 'Evaluation shipment not found')
    try:
        binding, key = store.decrypt(session.sealed_key.encode()).decode().split('\n', 1)
        if binding != str(id):
            raise ValueError
    except (InvalidToken, ValueError):
        raise HTTPException(503, 'Evaluator credentials unavailable') from None
    result = asyncio.run(recover_turn(db, conversation, event, shipment, key, data.text, channel='evaluator'))
    if not result.recorded:
        record_reply(db, conversation, result.reply, 'evaluator')
        db.commit()
    return Replies(messages=[Reply(text=result.reply)])


@dataclass(frozen=True)
class Recovered:
    reply: str
    decision: str
    verified: bool = False
    recorded: bool = False


async def tell_courier(key, shipment):
    """Pass an opt-out to the courier account that owns the shipment."""
    if key:
        await notify_courier(gateway_for(key), shipment.tenant_id, shipment.id, shipment.awb)


def record_reply(db, conversation, reply, channel):
    db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                   actor='agent', channel=channel,
                   protected_text=stored_reply(reply)))


def latest_message(db, conversation, *actors, after=None):
    query = select(Message).where(Message.conversation_id == conversation.id, Message.tenant_id == conversation.tenant_id)
    if actors:
        query = query.where(Message.actor.in_(actors))
    if after:
        query = query.where(Message.created_at > after)
    return db.scalar(query.order_by(Message.created_at.desc(), Message.id.desc()).limit(1))


def newest_at(db, conversation):
    return db.scalar(select(func.max(Message.created_at)).where(Message.conversation_id == conversation.id))


def keep_words(db, conversation, words, channel, since):
    """Replace this turn's stored decision with what the tester typed. Earlier messages are never touched."""
    db.flush()
    if spoken := latest_message(db, conversation, 'customer', after=since):
        spoken.protected_text, spoken.channel = words, channel
    else:
        db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id, actor='customer',
                       channel=channel, protected_text=words))
        db.flush()


def told_already(conversation, last_said, reply):
    """A customer waiting for a person hears so once, not after every message."""
    return bool(conversation.owner == 'HUMAN' and last_said
                and (last_said.actor == 'operator' or last_said.protected_text == reply))


def finish_turn(db, conversation, result, channel, since, words=None, *, spoken_as=None):
    """Save what the web chat shows after a turn. `since` is the time of the last message before it.

    `words` is given only for made-up or disposable parcels. There the chat keeps both sides in full.
    """
    if words:
        keep_words(db, conversation, words, spoken_as or channel, since)
    if result.recorded or told_already(conversation, latest_message(db, conversation, 'agent', 'operator'), result.reply):
        return
    if words:
        db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id, actor='agent', channel=channel,
                       protected_text=result.reply))
    else:
        record_reply(db, conversation, result.reply, channel)


async def recover_turn(db, conversation, event, shipment, key, message, *, channel, confirmable=True,
                       message_id=None) -> Recovered:
    """Run one customer turn through the shared rules. The caller holds the conversation lock.

    Callers without trustworthy evidence that the customer answered the current offer pass confirmable=False.
    """
    revision = conversation.revision
    proposals = db.scalars(select(Proposal).where(
        Proposal.tenant_id == conversation.tenant_id, Proposal.conversation_id == conversation.id,
    ).order_by(Proposal.revision.desc())).all()
    shown = next((row for row in proposals if row.revision == revision), None)
    said = db.execute(select(Message.protected_text, Message.created_at).where(
        Message.tenant_id == conversation.tenant_id, Message.conversation_id == conversation.id, Message.actor == 'agent',
    ).order_by(Message.created_at.desc(), Message.id.desc()).limit(2)).all()
    # Two different addresses are stored as the same words, so replies from before the open offer do not count.
    since = shown.created_at if shown and shown.confirmation_status == 'pending' else None
    earlier = [words for words, at in said if since is None or at >= since]
    told = draft_of(shown)['given'] if shown and shown.action == 'address' else {}
    result = await _take_turn(db, conversation, event, shipment, key, message, channel=channel, confirmable=confirmable,
                              message_id=message_id,
                              proposal=shown, last_address=next((row for row in proposals if row.action == 'address'), None),
                              last_reply=said[0].protected_text if said else None)
    if result.decision != TurnDecision.CONTINUE or conversation.owner != 'AI':
        return result
    db.flush()
    repeated = not is_agreement(message) and earlier == [stored_reply(result.reply)] * 2
    if conversation.revision == revision and not repeated and (since is None or offer_text(shown, conversation.language) in result.reply):
        db.commit()
        return result  # No offer was opened or left behind, so there is nothing to lock again for.
    db.refresh(conversation, with_for_update=True)
    if conversation.owner != 'AI' or conversation.state not in OPEN_STATES:
        return result
    reply, current = result.reply, current_proposal(db, conversation)
    offered = current is not None and current.confirmation_status == 'pending'
    if repeated and current and current.action == 'address' and draft_of(current)['given'] != told:
        repeated = False  # The customer gave another part of the address, so the conversation is moving on.
    if repeated and (conversation.revision == revision or not offered):
        # The same reply for the third time helps nobody. A person is asked to look, and the customer may still go on.
        reply = outcome('stuck', conversation.language)
        flag_for_person(db, conversation, event)
        if result.recorded and (latest := db.scalar(select(Message).where(
                Message.conversation_id == conversation.id, Message.tenant_id == conversation.tenant_id, Message.actor == 'agent',
        ).order_by(Message.created_at.desc(), Message.id.desc()).limit(1))):
            latest.protected_text = reply
    if offered and offer_text(current, conversation.language) not in reply:
        # A yes always answers the last thing the customer read. An offer that is not in this reply can no longer be confirmed.
        withdraw(db, conversation, current)
    db.commit()
    return replace(result, reply=reply)


def unfinished_move(last):
    """The last address draft of a customer who has moved and never confirmed the new address.

    Talk about something else must not bring the old address back.
    """
    return last if last and last.confirmation_status != 'confirmed' and draft_of(last)['moved'] else None


async def _take_turn(db, conversation, event, shipment, key, message, *, channel, confirmable, message_id, proposal,
                     last_address, last_reply) -> Recovered:
    confirmation_requested = confirmable and proposal is not None and decide_turn(
        message, state='AWAITING_CONFIRMATION', current_revision=conversation.revision,
        presented_revision=proposal.revision, action=proposal.action,
    ) == TurnDecision.CONFIRMED
    result = process_turn(db, conversation, event, Turn(
        text=message, proposal_id=proposal.id if proposal and confirmable else None, message_id=message_id), channel=channel)
    decision = result['decision']
    # Read before the turn is applied, because a new request can replace this draft.
    prior = proposal if (proposal and proposal.action == 'address' and proposal.revision == conversation.revision
                         and proposal.confirmation_status in {'pending', 'collecting'}) else None
    left = None if prior or decision != TurnDecision.CONTINUE else unfinished_move(last_address)
    turn = address_turn(message, proposal=prior or left)
    verified = unread_address = False
    if decision == TurnDecision.STOP_CONTACT:
        reply = outcome('stop', conversation.language)
        db.commit()  # A repeated STOP still holds the conversation lock here.
        await tell_courier(key, shipment)
    elif confirmation_requested and proposal.confirmation_status == 'confirmed':
        if proposal.action == 'reattempt':
            attempt = Attempt.model_validate(proposal.payload)
            reply, verified = await execute_reattempt(key, shipment, proposal, attempt, conversation.language)
            if reply == outcome('date_expired', conversation.language):
                db.refresh(conversation, with_for_update=True)
                if conversation.revision == proposal.revision and conversation.state in OPEN_STATES:
                    withdraw(db, conversation, proposal)  # Nothing was sent, so the customer can choose another slot.
        elif proposal.action in {'address', 'payment-mode', 'rto'}:
            async with gateway_for(key) as gateway:
                reply, verified = await execute(gateway, shipment, proposal, language=conversation.language)
        else:
            reply, verified = outcome('support', conversation.language), False
        if verified and conversation.state == 'RESOLVED' and last_reply in {
                *OUTCOMES['change_after_done'].values(), *OUTCOMES['change_while_checking'].values()}:
            reply = outcome('change_after_done', conversation.language)  # A yes cannot approve a change that was never offered.
        elif verified:
            db.refresh(conversation, with_for_update=True)
            if conversation.state == 'AWAITING_CONFIRMATION':
                for state in ('EXECUTING', 'VERIFYING', 'RESOLVED'):
                    conversation.state = transition(conversation.state, state)
    elif result.get('reply'):
        reply = result['reply']
    elif action := requested_action(
        message, result['interpretation'], collecting_address=bool(prior and prior.confirmation_status == 'collecting'),
        turn=turn, active=prior is not None, address_issue=event.reason == 'ADDRESS_ISSUE' or left is not None,
    ):
        revision = conversation.revision
        if action not in shipment_policy(db, conversation.tenant_id, shipment.id).actions:
            return Recovered(outcome('not_offered', conversation.language), decision)
        note = (outcome('address_first', conversation.language)
                if action == 'address' and 'reattempt' in {result['interpretation']['primary'], *result['interpretation']['secondary']} else '')
        draft = advance(draft_of(prior or left) if prior or left else empty_draft(), turn) if action == 'address' else None
        try:
            async with gateway_for(key) as gateway:
                payload, reply = await prepare(gateway, shipment.awb, action, draft=draft, language=conversation.language)
        except TMSError:
            payload, reply = None, outcome('courier_unavailable', conversation.language)
        reply = note + reply
        db.refresh(conversation, with_for_update=True)
        if (conversation.revision != revision
                or conversation.state not in {'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'}
                or blocked(db, conversation.tenant_id, shipment.id)):
            reply = outcome('conversation_changed', conversation.language)
        else:
            current = db.scalar(select(Proposal).where(
                Proposal.conversation_id == conversation.id, Proposal.tenant_id == conversation.tenant_id,
                Proposal.revision == conversation.revision))
            if current and current.confirmation_status == 'confirmed':
                reply = outcome('already_confirmed', conversation.language)
            else:
                if current:
                    current.confirmation_status = 'superseded'
                conversation.revision += 1
                if payload:
                    if conversation.state != 'AWAITING_CONFIRMATION':
                        conversation.state = transition(conversation.state, 'AWAITING_CONFIRMATION')
                    db.add(Proposal(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                                    revision=conversation.revision, action=action, payload=payload))
                elif conversation.state in {'CONTACTED', 'AWAITING_CONFIRMATION'}:
                    conversation.state = transition(conversation.state, 'COLLECTING')
                if not payload and action == 'address':
                    db.add(Proposal(tenant_id=conversation.tenant_id, conversation_id=conversation.id,
                                    revision=conversation.revision, action='address',
                                    confirmation_status='collecting', payload={'draft': draft}))
    elif (prior and result['interpretation']['primary'] in {Intent.UNKNOWN, Intent.ADDRESS} and (
            turn.refused or prior.confirmation_status == 'pending' and result['interpretation']['primary'] == Intent.ADDRESS)):
        # "That is not it" cancels the offer even when it does not say what is wrong.
        reply, revision = outcome('address_rejected', conversation.language), conversation.revision
        db.refresh(conversation, with_for_update=True)
        if (conversation.revision != revision or conversation.state not in OPEN_STATES or conversation.owner != 'AI'
                or blocked(db, conversation.tenant_id, shipment.id)):
            return Recovered(outcome('conversation_changed', conversation.language), decision)
        prior.confirmation_status = 'superseded'
        conversation.revision += 1
        if conversation.state == 'AWAITING_CONFIRMATION':
            conversation.state = transition(conversation.state, 'COLLECTING')
        db.add(Proposal(tenant_id=conversation.tenant_id, conversation_id=conversation.id, revision=conversation.revision,
                        action='address', confirmation_status='collecting', payload={'draft': draft_of(prior)}))
        unread_address = True
    elif prior and prior.confirmation_status == 'collecting' and result['interpretation']['primary'] in {Intent.UNKNOWN, Intent.ADDRESS}:
        draft = draft_of(prior)
        reply = (address_question(missing_parts(draft), conversation.language, moved=True)
                 if draft['moved'] and missing_parts(draft) else outcome('address_fields', conversation.language))
        unread_address = True
    elif result['interpretation']['primary'] in {Intent.ADDRESS, Intent.PREPAID, Intent.REFUSAL}:
        reply = outcome('clarify', conversation.language)
    elif (proposal and proposal.confirmation_status == 'pending' and conversation.state == 'AWAITING_CONFIRMATION'
            and proposal.revision == conversation.revision):
        # An unclear answer neither confirms nor cancels the offer, so ask about the same offer again.
        reply = offer_text(proposal, conversation.language)
    else:
        reply = outcome('address_fields' if event.reason == 'ADDRESS_ISSUE' else 'ask_slot', conversation.language)
    config = settings()
    if (unread_address and config.enable_nvidia_clarification and not isinstance(key, DemoKey)
            and decision == TurnDecision.CONTINUE):
        provider = NvidiaProvider(config.nvidia_api_key.get_secret_value(), config.nvidia_model)
        asked_revision = conversation.revision
        draft = draft_of(prior)
        part = await suggest_address_part(provider, conversation.language, message, given=draft['given'],
                                          missing=missing_parts(draft) if draft['moved'] else FIELDS)
        if provider.usage['requests']:
            observe('ai_clarification', 'healthy' if part else 'degraded')
        db.refresh(conversation, with_for_update=True)
        if blocked(db, conversation.tenant_id, shipment.id):
            reply = outcome('stop', conversation.language)
        elif conversation.owner == 'HUMAN':
            reply = outcome('human_owned', conversation.language)
        elif conversation.revision != asked_revision:
            reply = outcome('conversation_changed', conversation.language)
        elif part:
            reply = address_question([part], conversation.language, moved=draft['moved'])
    # Guests never spend the owner's model allowance.
    if (config.enable_nvidia_clarification and not isinstance(key, DemoKey) and proposal is None and decision == TurnDecision.CONTINUE
            and not result.get('reply') and result['interpretation']['needs_clarification']
            and result['interpretation']['secondary']):
        provider = NvidiaProvider(config.nvidia_api_key.get_secret_value(), config.nvidia_model)
        advisory_revision = conversation.revision
        hint = await suggest_clarification(Interpretation.model_validate(result['interpretation']), provider)
        if provider.usage['requests']:
            observe('ai_clarification', 'healthy' if hint else 'degraded')
        db.refresh(conversation, with_for_update=True)
        if blocked(db, conversation.tenant_id, shipment.id):
            reply = outcome('stop', conversation.language)
        elif conversation.owner == 'HUMAN':
            reply = outcome('human_owned', conversation.language)
        elif conversation.revision != advisory_revision or conversation.state not in {'CONTACTED', 'COLLECTING'}:
            reply = outcome('conversation_changed', conversation.language)
        elif hint:
            reply = (outcome(f'advisory_{hint.value}', conversation.language)
                     + outcome('advisory_instructions', conversation.language))
    # process_turn already stores its own agent reply for customer-facing channels, except the notice that a person has taken over.
    return Recovered(reply, decision, verified,
                     recorded=channel != 'evaluator' and bool(result.get('reply')) and conversation.owner == 'AI')


async def execute_reattempt(key, shipment, proposal, attempt, language):
    today = datetime.now(INDIA_TIME).date()
    if not today <= attempt.date <= today + timedelta(days=3) or attempt.date.weekday() == 6 or slot_passed(attempt.date, attempt.slot):
        return outcome('date_expired', language), False
    try:
        async with gateway_for(key) as gateway:
            status = await submit_reattempt(gateway, shipment.tenant_id, shipment.awb, attempt, UUID(proposal.id),
                                            require_confirmed=True)
            if status == 'uncertain':
                status = await reconcile_reattempt(gateway, shipment.tenant_id, UUID(proposal.id))
            if status in {'verified', 'observed_match'}:
                current = await gateway.get_shipment(shipment.awb)
                if current.next_attempt == attempt:
                    return VERIFIED.get(language, VERIFIED['en']), True
            if status == 'rejected':
                return outcome('slot_rejected', language), False
    except TMSError:
        pass
    return outcome('uncertain', language), False
