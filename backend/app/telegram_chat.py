"""Genuine Telegram chats for approved test accounts on disposable sandbox parcels.

Every message goes through `recover_turn`, like the other channels. This module only decides who may speak, which parcel
they speak about, and whether they had received the offer they are answering.
"""
import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from typing import Literal

from fastapi import APIRouter, Body, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import evaluator
from app.brand_policy import shipment_policy
from app.config import settings
from app.console_health import observe
from app.db import SessionLocal, get_db
from app.evaluator import VERIFIED, record_reply, recover_turn
from app.models import (Conversation, Message, MessageDelivery, NDREvent, Proposal, Shipment, TelegramLink,
                        TelegramUpdate, TimelineEvent, User)
from app.reconciliation_jobs import courier_linked
from app.recovery import blocked
from app.recovery_copy import opening, outcome
from app.security import current_user, require_membership
from app.state import transition
from app.telegram import MessagingError, TelegramMessenger
from app.tms import Page, TMSError
from app.tms_sync import checkpoint, persist_page
from app.web_security import Throttle

router = APIRouter(prefix='/api/v1')
logger = logging.getLogger(__name__)

HOOK = '/api/v1/telegram/webhook'
OLDEST = timedelta(hours=1)  # A message that waited longer is not acted on.
CLOCK_DRIFT = timedelta(minutes=5)
STUCK = timedelta(minutes=3)
MAX_WORDS = 2000
sender_turns = Throttle(limit=20, seconds=60)
stranger_replies = Throttle(limit=2, seconds=3600)
new_tests = Throttle(limit=10, seconds=600)
SECRET_FORM = re.compile(r'[A-Za-z0-9_-]{32,256}')
START = re.compile(r'/start(?:@\w+)?(?:\s+(\S+))?\s*')
LONG_NUMBER = re.compile(r'\+?\d(?:[ -]?\d){9,}')


# Configuration

def testers():
    """Approved accounts as label: Telegram ID, from `label=ID` pairs separated by commas."""
    pairs = (item.split('=', 1) for item in settings().telegram_test_allowlist.get_secret_value().split(',') if '=' in item)
    return {label.strip()[:40]: int(number) for label, number in pairs
            if label.strip() and number.strip().isascii() and number.strip().isdecimal()}


def missing_settings():
    config = settings()
    present = {
        'TELEGRAM_BOT_TOKEN': config.telegram_bot_token.get_secret_value(),
        'TELEGRAM_WEBHOOK_SECRET': SECRET_FORM.fullmatch(config.telegram_webhook_secret.get_secret_value()),
        'TELEGRAM_BOT_USERNAME': re.fullmatch(r'\w{5,32}', bot_name()),
        'TELEGRAM_TEST_ALLOWLIST': testers(),
        'PUBLIC_BASE_URL': config.public_base_url.startswith('https://'),
    }
    return [name for name, value in present.items() if not value]


def bot_name():
    return settings().telegram_bot_username.strip().removeprefix('@')


def receiving():
    """The webhook can open before the allowlist is filled in, so a tester can learn their own Telegram ID."""
    return settings().enable_telegram and not {'TELEGRAM_BOT_TOKEN', 'TELEGRAM_WEBHOOK_SECRET'} & set(missing_settings())


def messenger():
    return TelegramMessenger(settings().telegram_bot_token.get_secret_value())


# Outgoing messages

@dataclass(frozen=True)
class Outgoing:
    chat_id: int | None
    text: str
    message_id: str | None = None  # None for a short notice that is not part of the recovery conversation.


def queue_reply(db, conversation, message, words):
    """Save the intent to send with the message itself. Returns None when the conversation is not on Telegram."""
    link = db.scalar(select(TelegramLink).where(
        TelegramLink.conversation_id == conversation.id, TelegramLink.tenant_id == conversation.tenant_id,
        TelegramLink.used_at.is_not(None), TelegramLink.closed_at.is_(None)))
    if link is None:
        return None
    message.channel = 'telegram'
    db.flush()
    db.add(MessageDelivery(message_id=message.id, tenant_id=conversation.tenant_id))
    return Outgoing(testers().get(link.recipient_label), words, message.id)


def dispatch(outgoing):
    """Send once, after everything is saved and no lock is held."""
    if outgoing is None:
        return
    values = {'status': 'failed', 'error': 'not_approved'}
    if outgoing.chat_id is not None and settings().enable_telegram:
        try:
            sent = asyncio.run(messenger().send(str(outgoing.chat_id), outgoing.text))
            values = {'status': 'sent', 'error': None, 'provider_message_id': sent.id, 'sent_at': sent.at}
        except MessagingError as error:
            values = {'status': 'uncertain' if error.uncertain else 'failed', 'error': error.category}
            logger.warning('Telegram message not confirmed: %s', error.category)
        observe('telegram', 'healthy' if values['status'] == 'sent' else 'degraded')
    if outgoing.message_id is None:
        return
    with SessionLocal.begin() as db:
        delivery = db.get(MessageDelivery, outgoing.message_id)
        for name, value in values.items():
            setattr(delivery, name, value)
        if values['status'] != 'sent':
            shipment = db.scalar(select(NDREvent.shipment_id).join(Conversation, Conversation.ndr_event_id == NDREvent.id).join(
                Message, Message.conversation_id == Conversation.id).where(Message.id == outgoing.message_id))
            db.add(TimelineEvent(tenant_id=delivery.tenant_id, shipment_id=shipment, event_type='telegram_delivery',
                                 metadata_json={'status': values['status'], 'reason': values['error']}))


# Incoming updates

class Person(BaseModel):
    id: int
    is_bot: bool = False


class Chat(BaseModel):
    id: int
    type: str


class Incoming(BaseModel):
    date: int = Field(ge=0, le=253402300799)
    chat: Chat
    sender: Person = Field(alias='from')
    text: str | None = None

    @property
    def at(self):
        return datetime.fromtimestamp(self.date, timezone.utc)


class Update(BaseModel):
    update_id: int = Field(ge=0, lt=2**63)
    message: Incoming


def authentic(secret: str = Header(default='', alias='X-Telegram-Bot-Api-Secret-Token')):
    if not receiving():
        raise HTTPException(404)
    if not compare_digest(secret.encode(), settings().telegram_webhook_secret.get_secret_value().encode()):
        raise HTTPException(401, 'Invalid credentials')


def claim(db, update_id):
    """Take an update once. A crashed one can be taken again, and one still running is left alone."""
    now = datetime.now(timezone.utc)
    db.execute(delete(TelegramUpdate).where(TelegramUpdate.received_at < now - timedelta(days=7)))
    taken = db.scalar(insert(TelegramUpdate).values(update_id=update_id, status='processing', attempts=1, received_at=now)
                      .on_conflict_do_nothing().returning(TelegramUpdate.update_id))
    if taken is None:
        taken = db.scalar(update(TelegramUpdate).where(
            TelegramUpdate.update_id == update_id, TelegramUpdate.attempts < 3,
            (TelegramUpdate.status == 'retry')
            | ((TelegramUpdate.status == 'processing') & (TelegramUpdate.received_at < now - STUCK)),
        ).values(status='processing', attempts=TelegramUpdate.attempts + 1, received_at=now)
            .returning(TelegramUpdate.update_id))
    row = db.execute(select(TelegramUpdate.status, TelegramUpdate.received_at).where(TelegramUpdate.update_id == update_id)).one()
    db.commit()
    if taken is not None:
        return 'taken'
    return 'busy' if row.status == 'processing' and row.received_at >= now - STUCK else 'duplicate'


def settle(db, update_id, status):
    db.execute(update(TelegramUpdate).where(TelegramUpdate.update_id == update_id).values(status=status))


@router.post('/telegram/webhook', include_in_schema=False)
def receive(body: dict = Body(), _: None = Depends(authentic), db: Session = Depends(get_db)):
    # A plain route runs in a worker thread, so a slow courier or database does not stop other requests.
    try:
        incoming = Update.model_validate(body)
    except ValidationError:
        return {'status': 'ignored'}  # Not a message. An error would make Telegram repeat it.
    state = claim(db, incoming.update_id)
    if state == 'busy':
        raise HTTPException(503, 'Still being handled')
    if state == 'duplicate':
        return {'status': 'duplicate'}
    try:
        outgoing = handle(db, incoming.message)
        # Closed before sending, so a crash can lose a reply but never repeat one.
        settle(db, incoming.update_id, 'done')
        db.commit()
    except Exception as error:
        db.rollback()
        settle(db, incoming.update_id, 'retry')
        db.commit()
        logger.error('Telegram update failed: %s', type(error).__name__)  # The message itself may hold customer words.
        raise HTTPException(503, 'Try again') from None
    dispatch(outgoing)
    return {'status': 'answered' if outgoing else 'ignored'}


def handle(db, message):
    account, words = message.sender.id, message.text
    if message.chat.type != 'private' or message.chat.id != account or message.sender.is_bot:
        return None
    if not -CLOCK_DRIFT <= datetime.now(timezone.utc) - message.at <= OLDEST:
        return None
    start = START.fullmatch(words) if words else None
    label = next((name for name, number in testers().items() if number == account), None)
    if label is None:
        if not start or stranger_replies.blocked(account):
            return None
        stranger_replies.hit(account)
        return Outgoing(account, f'This is a private test bot. Your Telegram ID is {account}. '
                                 'The owner must approve it before the bot can help you.')
    if sender_turns.blocked(account):
        return None
    sender_turns.hit(account)
    if start and start[1]:
        return connect_parcel(db, account, label, start[1])
    row = db.execute(select(TelegramLink, Conversation, NDREvent, Shipment).join(
        Conversation, Conversation.id == TelegramLink.conversation_id).join(
        NDREvent, NDREvent.id == Conversation.ndr_event_id).join(Shipment, Shipment.id == NDREvent.shipment_id).where(
        TelegramLink.recipient_label == label, TelegramLink.used_at.is_not(None), TelegramLink.closed_at.is_(None),
        TelegramLink.tenant_id == settings().tms_tenant_id).with_for_update(of=Conversation)).one_or_none()
    if row is None:
        return Outgoing(account, 'No delivery is linked to this chat. Open a new test link from the Artioq console.')
    _, conversation, event, shipment = row
    if blocked(db, conversation.tenant_id, shipment.id):
        return None
    if start:
        return Outgoing(account, f'This chat is about parcel {shipment.awb}. Reply in your own words, or send STOP to end it.')
    if not words or not words.strip():
        return Outgoing(account, 'Please send your reply as text.')
    if len(words) > MAX_WORDS:
        return Outgoing(account, 'That message is too long. Please send a shorter one.')
    return take_turn(db, conversation, event, shipment, words.strip(), message.at)


def connect_parcel(db, account, label, token):
    link = db.scalar(select(TelegramLink).where(
        TelegramLink.token_hash == sha256(token.encode()).hexdigest()).with_for_update())
    if link and link.used_at and link.recipient_label == label and not link.closed_at:
        return None  # Telegram sends the same /start again when the link is pressed twice.
    now = datetime.now(timezone.utc)
    if link is None or link.used_at or link.expires_at <= now or not courier_linked(link.tenant_id):
        return Outgoing(account, 'This link was already used or has expired. Create a new one in the Artioq console.')
    db.execute(update(TelegramLink).where(
        TelegramLink.recipient_label == label, TelegramLink.closed_at.is_(None), TelegramLink.id != link.id,
    ).values(closed_at=now))
    link.used_at, link.recipient_label = now, label
    conversation = db.scalar(select(Conversation).where(Conversation.id == link.conversation_id).with_for_update())
    event = db.get(NDREvent, conversation.ndr_event_id)
    if conversation.state == 'NEW':
        conversation.state = transition(conversation.state, 'CONTACTED')
    db.add(TimelineEvent(tenant_id=link.tenant_id, shipment_id=link.shipment_id, event_type='telegram_connected',
                         metadata_json={'conversation_id': conversation.id}))
    policy = shipment_policy(db, link.tenant_id, link.shipment_id)
    return reply(db, conversation, opening(event.reason, conversation.language, policy.tone))


def reply(db, conversation, words):
    record_reply(db, conversation, words, 'telegram')
    db.flush()
    return queue_reply(db, conversation, latest(db, conversation), words)


def latest(db, conversation, *actors, after=None):
    query = select(Message).where(Message.conversation_id == conversation.id, Message.tenant_id == conversation.tenant_id)
    if actors:
        query = query.where(Message.actor.in_(actors))
    if after:
        query = query.where(Message.created_at > after)
    return db.scalar(query.order_by(Message.created_at.desc(), Message.id.desc()).limit(1))


def offer_was_seen(db, conversation, at):
    """A yes counts only if Telegram delivered the current offer before the customer wrote it."""
    proposal = db.scalar(select(Proposal).where(
        Proposal.conversation_id == conversation.id, Proposal.tenant_id == conversation.tenant_id,
        Proposal.revision == conversation.revision))
    message = latest(db, conversation, 'agent', 'operator')
    delivery = db.get(MessageDelivery, message.id) if message else None
    return bool(proposal and proposal.created_at and delivery and delivery.status == 'sent'
                and message.created_at >= proposal.created_at and delivery.sent_at <= at)


def take_turn(db, conversation, event, shipment, words, at):
    previous = latest(db, conversation, 'agent', 'operator')
    before = db.scalar(select(func.max(Message.created_at)).where(Message.conversation_id == conversation.id))
    result = asyncio.run(recover_turn(
        db, conversation, event, shipment, settings().tms_api_key.get_secret_value(), words,
        channel='telegram', confirmable=offer_was_seen(db, conversation, at)))
    # The tester is approved and the parcel is disposable, so their words are kept, except long numbers.
    shown = LONG_NUMBER.sub('•••', words)
    if spoken := latest(db, conversation, 'customer', after=before):
        spoken.protected_text = shown
    else:
        db.add(Message(tenant_id=conversation.tenant_id, conversation_id=conversation.id, actor='customer',
                       channel='telegram', protected_text=shown))
        db.flush()
    if conversation.owner == 'HUMAN' and previous and (previous.actor == 'operator' or previous.protected_text == result.reply):
        return None  # The customer was already told that a person is replying.
    if recorded := latest(db, conversation, 'agent', after=before):
        return queue_reply(db, conversation, recorded, result.reply)
    return reply(db, conversation, result.reply)


def report_settled_change(tenant_id, operation_id):
    """Tell the customer once when a later read proves the change that was unclear during the chat."""
    with SessionLocal.begin() as db:
        proposal = db.scalar(select(Proposal).where(Proposal.id == str(operation_id), Proposal.tenant_id == tenant_id))
        conversation = proposal and db.scalar(select(Conversation).where(
            Conversation.id == proposal.conversation_id, Conversation.tenant_id == tenant_id).with_for_update())
        if not conversation or conversation.state != 'RESOLVED' or conversation.owner != 'AI':
            return
        event = db.get(NDREvent, conversation.ndr_event_id)
        words = VERIFIED.get(conversation.language, VERIFIED['en']) if proposal.action == 'reattempt' else outcome(
            {'address': 'address_verified', 'payment-mode': 'prepaid_verified', 'rto': 'return_verified'}[proposal.action],
            conversation.language)
        connected = db.scalar(select(TelegramLink.id).where(
            TelegramLink.conversation_id == conversation.id, TelegramLink.used_at.is_not(None), TelegramLink.closed_at.is_(None)))
        if not connected or blocked(db, tenant_id, event.shipment_id) or db.scalar(select(Message.id).where(
                Message.conversation_id == conversation.id, Message.actor == 'agent', Message.protected_text == words).limit(1)):
            return
        outgoing = reply(db, conversation, words)
    dispatch(outgoing)


# Console

class NewTest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    language: Literal['en', 'hi', 'hinglish', 'ta'] = 'en'
    reason: Literal['CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'FUTURE_DELIVERY_REQUESTED', 'CUSTOMER_REFUSED',
                    'COD_NOT_READY'] = 'CUSTOMER_NOT_REACHABLE'


def ready_admin(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    require_membership(tenant_id, user, db, ('admin',))
    if not settings().enable_telegram:
        raise HTTPException(409, 'Telegram is turned off on this server')
    if not courier_linked(tenant_id):
        raise HTTPException(409, 'This workspace is not linked to the Dellivery sandbox')
    db.commit()
    return user


@router.get('/tenants/{tenant_id}/telegram')
def telegram_status(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    missing = missing_settings()
    return {'state': 'disabled' if not settings().enable_telegram else 'incomplete' if missing else 'configured',
            'missing': missing, 'bot': bot_name() or None, 'testers': sorted(testers()), 'linked': courier_linked(tenant_id)}


@router.post('/tenants/{tenant_id}/telegram/connect')
def connect(_: User = Depends(ready_admin)):
    """Register the webhook from the server, so the owner never handles an address that contains the token."""
    missing = {'TELEGRAM_BOT_TOKEN', 'TELEGRAM_WEBHOOK_SECRET', 'PUBLIC_BASE_URL'} & set(missing_settings())
    if missing:
        raise HTTPException(409, 'Set these first: ' + ', '.join(sorted(missing)))
    config = settings()
    try:
        asyncio.run(messenger().set_webhook(config.public_base_url.rstrip('/') + HOOK,
                                            config.telegram_webhook_secret.get_secret_value()))
    except MessagingError as error:
        raise HTTPException(503, 'Telegram refused the bot token' if error.category == 'credentials'
                            else 'Telegram did not accept the webhook. Try again.') from None
    return {'status': 'connected'}


@router.post('/tenants/{tenant_id}/telegram/tests', status_code=201)
def create_test(tenant_id: str, data: NewTest, user: User = Depends(ready_admin), db: Session = Depends(get_db)):
    """Make a disposable sandbox parcel and a private link to it. Nobody is messaged until a tester presses Start."""
    if missing := missing_settings():
        raise HTTPException(409, 'Set these first: ' + ', '.join(missing))
    if new_tests.blocked(tenant_id):
        raise HTTPException(429, 'Too many new tests. Try again in a few minutes.')
    new_tests.hit(tenant_id)
    user_id = user.id
    db.rollback()  # No connection is held while the courier answers.

    async def make():
        async with evaluator.gateway_for(settings().tms_api_key.get_secret_value()) as gateway:
            awb = await gateway.create_sandbox_event(data.reason, data.language)
            return await gateway.find_open_events(awb)

    try:
        events = asyncio.run(make())
    except TMSError:
        events = []
    if len(events) != 1:
        raise HTTPException(503, 'The Dellivery sandbox did not create a test parcel. Try again.')
    checkpoint(tenant_id)
    persist_page(tenant_id, Page(data=events, page=1, per_page=50, total=1, next_page=None), None)
    token = token_urlsafe(32)
    event = db.scalar(select(NDREvent).where(
        NDREvent.tenant_id == tenant_id, NDREvent.external_event_id == events[0].ndr_id).with_for_update())
    conversation = db.scalar(select(Conversation).where(
        Conversation.tenant_id == tenant_id, Conversation.ndr_event_id == event.id).with_for_update())
    if conversation is None:  # Its existence also keeps the outreach simulator away from this parcel.
        policy = shipment_policy(db, tenant_id, event.shipment_id)
        conversation = Conversation(tenant_id=tenant_id, ndr_event_id=event.id, state='NEW',
                                    language=policy.language(events[0].preferred_language or data.language))
        db.add(conversation)
        db.flush()
    link = TelegramLink(tenant_id=tenant_id, shipment_id=event.shipment_id, conversation_id=conversation.id,
                        created_by=user_id, token_hash=sha256(token.encode()).hexdigest(),
                        expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings().telegram_link_minutes))
    db.add(link)
    db.commit()
    return {'url': f'https://t.me/{bot_name()}?start={token}', 'expires_at': link.expires_at, 'awb': events[0].awb,
            'event_id': event.id}
