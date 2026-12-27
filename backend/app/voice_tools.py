"""Provider-facing HTTPS boundary: tools the voice agent calls mid-call, and unsigned outcome notifications."""
import json
import logging
import re
import time
from hashlib import sha256
from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.brand_policy import shipment_policy
from app.config import settings
from app.db import get_db
from app.evaluator import VERIFIED, record_reply, recover_turn, tell_courier
from app.models import Message, Proposal, TMSOperation, VoiceCall, VoiceCallEvent, VoiceControl
from app.recovery import Turn, blocked, offer_text, process_turn
from app.reconciliation_jobs import courier_linked
from app.recovery_copy import OUTCOMES, opening, outcome
from app.recovery_policy import TurnDecision, decide_turn
from app.sarvam import CALL_REFERENCE
from app.state import transition
from app.voice_live import digest, lock_control, queue_check, utcnow
from app.voice_session import normalize_transcript, speech_render
from app.voice_simulator import TERMINAL, append, lock_episode

router = APIRouter(prefix='/api/v1/voice/sarvam')
MAX_TOOL_REQUESTS = 60
OPEN_STATES = {'CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION'}
SPOKEN = (('Reply yes', 'Say yes'), ('हाँ लिखें', 'हाँ कहें'), ('haan likhein', 'haan kahein'), ('ஆம் என்று பதிலளியுங்கள்', 'ஆம் என்று சொல்லுங்கள்'))
CLOSING = {
    'en': 'I can’t continue on this call. The delivery team can help. Goodbye.',
    'hi': 'इस कॉल पर आगे मदद नहीं हो पाएगी। डिलीवरी टीम मदद कर सकती है। नमस्ते।',
    'hinglish': 'Is call par aage help nahi ho paayegi. Delivery team madad kar sakti hai. Namaste.',
    'ta': 'இந்த அழைப்பில் என்னால் தொடர முடியவில்லை. டெலிவரி குழு உதவும். வணக்கம்.',
}
WAITING = {
    'en': 'I’m still checking that. One moment please.',
    'hi': 'अभी जाँच चल रही है। एक क्षण रुकिए।',
    'hinglish': 'Abhi check ho raha hai. Ek minute please.',
    'ta': 'இன்னும் சரிபார்க்கிறேன். ஒரு நிமிடம் காத்திருங்கள்.',
}
REVIEW = {
    'en': 'Thank you. I’ve noted your answer. The delivery team will check it before anything changes.',
    'hi': 'धन्यवाद। आपका जवाब दर्ज हो गया है। कोई भी बदलाव करने से पहले डिलीवरी टीम इसकी जाँच करेगी।',
    'hinglish': 'Dhanyavaad. Aapka jawab note kar liya hai. Koi bhi change karne se pehle delivery team check karegi.',
    'ta': 'நன்றி. உங்கள் பதிலைக் குறித்துக்கொண்டேன். எந்த மாற்றமும் செய்வதற்கு முன் டெலிவரி குழு சரிபார்க்கும்.',
}
logger = logging.getLogger(__name__)


class ToolRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    session: str = Field(min_length=20, max_length=100, repr=False)
    interaction_id: str = Field(min_length=1, max_length=160)
    transcript: str | list | None = Field(default=None, repr=False)


class Begin(ToolRequest):
    answer: Literal['available', 'wrong_person', 'declined']


class CustomerTurn(ToolRequest):
    utterance: str = Field(min_length=1, max_length=2000, repr=False)


class Signal(ToolRequest):
    kind: Literal['opt_out', 'human']


class ToolReply(BaseModel):
    say: str
    end_call: bool = False
    state: str


def spoken(reply, language):
    for label in OUTCOMES['payment_link'].values():
        reply = reply.split(label.rstrip())[0]
    reply = re.sub(r'https?://\S+', '', reply).strip()
    for written, voiced in SPOKEN:
        reply = reply.replace(written, voiced)
    return speech_render(reply, language)


def parse_transcript(value):
    """Return (role, text) turns, or None when the platform value is not a structured original transcript."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if not isinstance(value, list) or len(value) > 400:
        return None
    turns = []
    for item in value:
        if not isinstance(item, dict) or item.get('role') not in {'user', 'agent', 'assistant'}:
            return None
        # en_text is a machine translation, so it is never accepted as the customer's own words.
        words = item.get('content', item.get('text'))
        if not isinstance(words, str) or not words.strip():
            return None
        turns.append(('user' if item['role'] == 'user' else 'agent', words.strip()))
    return turns


def transcript_shape(value):
    """Describe the undocumented platform value for operators without recording what anyone said."""
    prefix = ''
    if isinstance(value, str):
        prefix = 'text'
        try:
            value, prefix = json.loads(value), 'json-text '
        except ValueError:
            return prefix
    if not isinstance(value, list):
        return prefix + type(value).__name__
    keys = {key for item in value if isinstance(item, dict) for key in item
            if key in {'role', 'content', 'text', 'en_text', 'turn_id', 'language_name'}}
    return f"{prefix}list[{','.join(sorted(keys))}] {'accepted' if parse_transcript(value) else 'not accepted'}"


def latest_customer_words(turns):
    """Return the last customer block and its position."""
    end = len(turns)
    while end and turns[end - 1][0] != 'user':
        end -= 1
    start = end
    while start and turns[start - 1][0] == 'user':
        start -= 1
    return ' '.join(words for _, words in turns[start:end])[:2000], start


def offer_was_spoken(turns, start, presented_turns):
    """The agent must have spoken after Artioq returned the offer and before the customer's answer."""
    return presented_turns is not None and any(role == 'agent' for role, _ in turns[presented_turns:start])


def authenticate(authorization: str = Header(default='')):
    secret = settings().sarvam_tool_auth_secret.get_secret_value()
    if not settings().enable_voice or settings().voice_provider != 'sarvam' or len(secret) < 32:
        raise HTTPException(404, 'Not found')
    if not compare_digest(authorization.encode(), f'Bearer {secret}'.encode()):
        raise HTTPException(401, 'Invalid credentials')


class ToolCall:
    """One authenticated tool request bound to a single call, episode and tenant."""

    def __init__(self, db, data, action):
        self.db, self.started = db, time.monotonic()
        logger.info('%s', json.dumps({'event': 'voice_transcript_shape', 'shape': transcript_shape(data.transcript)}))
        scope = select(VoiceCall).where(VoiceCall.session_hash == digest(data.session), VoiceCall.mode == 'live')
        found = db.scalar(scope)
        episode = lock_episode(db, found.tenant_id, found.conversation_id) if found else None
        if episode is None:
            raise HTTPException(401, 'Invalid session')
        self.conversation, self.event, self.shipment = episode
        self.call = db.scalar(scope.with_for_update().execution_options(populate_existing=True))
        if self.call.session_expires_at <= utcnow() or self.call.status in TERMINAL:
            raise HTTPException(401, 'Invalid session')
        if self.call.interaction_id is None:
            self.call.interaction_id = data.interaction_id
        elif self.call.interaction_id != data.interaction_id:
            raise HTTPException(401, 'Invalid session')
        content = data.model_dump(mode='json', exclude={'session'})
        identity = [action, content]
        self.key = self.request_key(identity)
        repeated = self.key
        if not parse_transcript(data.transcript):
            # Nothing in the body separates a retry from a customer who says the same words again later.
            # Number the requests: only a repeat of the latest one is a retry.
            earlier = db.scalar(select(func.count()).select_from(VoiceCallEvent).where(
                VoiceCallEvent.call_id == self.call.id, VoiceCallEvent.kind == f'tool_{action}'))
            self.key = self.request_key([*identity, earlier])
            repeated = self.request_key([*identity, earlier - 1])
        self.entry = db.scalar(select(VoiceCallEvent).where(
            VoiceCallEvent.call_id == self.call.id, VoiceCallEvent.event_key == repeated))
        self.replay = self.entry is not None
        if self.replay:
            return
        if db.scalar(select(func.count()).select_from(VoiceCallEvent).where(
                VoiceCallEvent.call_id == self.call.id)) >= MAX_TOOL_REQUESTS:
            raise HTTPException(429, 'Too many requests')
        self.entry = VoiceCallEvent(call_id=self.call.id, event_key=self.key, kind=f'tool_{action}')
        db.add(self.entry)
        db.flush()

    @staticmethod
    def request_key(identity):
        return sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()

    def replayed(self):
        """Answer a provider retry from the stored result without running the turn again."""
        saved = self.entry.response
        self.db.commit()
        return ToolReply(**saved) if saved else ToolReply(say=WAITING[self.language], state='in_progress')

    @property
    def language(self):
        return self.conversation.language if self.conversation.language in WAITING else 'en'

    def closed(self):
        """Reasons that disable every business action, whatever the agent reports."""
        control = self.db.get(VoiceControl, self.call.tenant_id, populate_existing=True)
        if blocked(self.db, self.call.tenant_id, self.shipment.id):
            return outcome('stop', self.language)
        if self.conversation.owner != 'AI':
            return outcome('human_owned', self.language)
        if (self.call.status in {'ending', 'reconciliation_required'} or control is None or control.paused
                or self.conversation.state not in OPEN_STATES
                or not shipment_policy(self.db, self.call.tenant_id, self.shipment.id).allow_voice):
            return CLOSING[self.language]
        return None

    def answer(self, reply, *, end=False, state=None):
        if end:
            # Sarvam documents no hang-up API. Business actions stop here even if the line stays open.
            self.call.status = 'ending'
            self.call.presented_proposal_id = None
        self.call.language = self.conversation.language
        result = ToolReply(say=spoken(reply, self.language), end_call=end, state=state or self.call.status)
        self.entry.response = result.model_dump()
        self.db.commit()
        logger.info('%s', json.dumps({'event': 'voice_tool', 'tool': self.entry.kind, 'state': result.state,
                                      'duration_ms': round((time.monotonic() - self.started) * 1000)}))
        return result

    def hand_off(self, result):
        """Stop automation and leave the episode for the delivery team."""
        proposal = self.db.scalar(select(Proposal).where(
            Proposal.conversation_id == self.conversation.id, Proposal.revision == self.conversation.revision,
            Proposal.confirmation_status.in_(('pending', 'collecting'))))
        if proposal:
            proposal.confirmation_status = 'superseded'
            self.conversation.revision += 1
        if self.conversation.state in OPEN_STATES:
            self.conversation.state = transition(self.conversation.state, 'NEEDS_REVIEW')
        self.call.outcome = result


@router.post('/begin', response_model=ToolReply, dependencies=[Depends(authenticate)])
def begin(data: Begin, db: Session = Depends(get_db)):
    """Record who answered. No delivery detail is returned until the recipient agrees to talk."""
    tool = ToolCall(db, data, 'begin')
    if tool.replay:
        return tool.replayed()
    if tool.call.answered_at is None:
        tool.call.answered_at = utcnow()
    if reply := tool.closed():
        return tool.answer(reply, end=True)
    if data.answer != 'available':
        if data.answer == 'wrong_person':
            tool.hand_off('wrong_recipient')
        else:
            tool.call.outcome = 'declined'
        return tool.answer(CLOSING[tool.language], end=True)
    if tool.call.status in {'dispatching', 'dispatch_uncertain', 'accepted'}:
        # A valid single-call session is itself proof that the provider accepted the request.
        tool.call.status, tool.call.consented_at, tool.call.failure = 'active', utcnow(), None
        append(db, tool.call, 'active', 'active')
    policy = shipment_policy(db, tool.call.tenant_id, tool.shipment.id)
    return tool.answer(opening(tool.event.reason, tool.language, policy.tone))


async def opt_out(tool):
    """Stop contact for the shipment and tell the courier once. This needs no consent and no open call state."""
    process_turn(tool.db, tool.conversation, tool.event, Turn(text='stop'), channel='voice', commit=False)
    tool.call.outcome = 'opted_out'
    answer = tool.answer(outcome('stop', tool.language), end=True)
    if courier_linked(tool.call.tenant_id):
        await tell_courier(settings().tms_api_key.get_secret_value(), tool.shipment)
    return answer


@router.post('/turn', response_model=ToolReply, dependencies=[Depends(authenticate)])
async def customer_turn(data: CustomerTurn, db: Session = Depends(get_db)):
    """Run a finished customer turn through the shared recovery engine."""
    tool = ToolCall(db, data, 'turn')
    if tool.replay:
        return tool.replayed()
    call, conversation = tool.call, tool.conversation
    reported = normalize_transcript(data.utterance)
    reply = tool.closed()
    introduced = call.consented_at is not None and call.status == 'active'
    if (reply or not introduced) and decide_turn(
            reported, state=conversation.state, current_revision=0, presented_revision=None) == TurnDecision.STOP_CONTACT:
        return await opt_out(tool)
    if reply:
        return tool.answer(reply, end=True)
    if not introduced:
        raise HTTPException(409, 'The call has not been introduced')
    turns = parse_transcript(data.transcript)
    words, start = latest_customer_words(turns) if turns else ('', 0)
    message = normalize_transcript(words) if words else reported
    current = db.scalar(select(Proposal).where(
        Proposal.conversation_id == conversation.id, Proposal.tenant_id == call.tenant_id,
        Proposal.revision == conversation.revision, Proposal.confirmation_status == 'pending'))
    offered = current if current and current.id == call.presented_proposal_id else None

    def decision(value):
        return decide_turn(value, state='AWAITING_CONFIRMATION', current_revision=0, presented_revision=0,
                           action=current.action if current else None)

    if decision(reported) == TurnDecision.STOP_CONTACT:
        message = reported
    agreed = decision(message) == TurnDecision.CONFIRMED
    evidence = bool(words and offered and offer_was_spoken(turns, start, call.presented_turns))
    confirmable = evidence and settings().voice_confirmation_evidence == 'transcript'
    if agreed and offered and not confirmable and (evidence or not turns):
        # The agent reports agreement but Artioq has no approved proof of the customer's words.
        tool.hand_off('confirmation_needs_review')
        db.add(Message(tenant_id=call.tenant_id, conversation_id=conversation.id, actor='customer',
                       channel='voice', protected_text='confirmation_needs_review'))
        record_reply(db, conversation, REVIEW[tool.language], 'voice')
        return tool.answer(REVIEW[tool.language], end=True)
    if agreed and current and not confirmable:
        call.presented_proposal_id, call.presented_turns = current.id, len(turns) if turns else None
        return tool.answer(offer_text(current, tool.language))
    revision = conversation.revision
    db.commit()  # Persist the request identity before any courier request.
    db.refresh(conversation, with_for_update=True)
    confirmable = confirmable and conversation.revision == revision
    result = await recover_turn(db, conversation, tool.event, tool.shipment,
                                settings().tms_api_key.get_secret_value(), message,
                                channel='voice', confirmable=confirmable)
    if not result.recorded:
        record_reply(db, conversation, result.reply, 'voice')
    db.flush()
    db.refresh(call, with_for_update=True)
    reply = result.reply
    if result.decision == TurnDecision.STOP_CONTACT:
        call.outcome = 'opted_out'
        return tool.answer(reply, end=True)
    if result.decision == TurnDecision.CONFIRMED:
        call.outcome = 'recovered_verified' if result.verified else 'verification_pending'
        call.presented_proposal_id = None
        return tool.answer(reply, end=True, state='verified' if result.verified else 'verification_pending')
    if conversation.state not in OPEN_STATES or conversation.owner != 'AI':
        call.outcome = call.outcome or 'handed_off'
        return tool.answer(reply, end=True)
    pending = db.scalar(select(Proposal).where(
        Proposal.conversation_id == conversation.id, Proposal.tenant_id == call.tenant_id,
        Proposal.revision == conversation.revision, Proposal.confirmation_status == 'pending'))
    if pending and current and pending.id == current.id and offer_text(pending, tool.language) not in reply:
        reply = offer_text(pending, tool.language)
    call.presented_proposal_id = pending.id if pending else None
    call.presented_turns = len(turns) if pending and turns else None
    return tool.answer(reply)


@router.post('/signal', response_model=ToolReply, dependencies=[Depends(authenticate)])
async def signal(data: Signal, db: Session = Depends(get_db)):
    """Accept the agent's report that the customer wants contact to stop or wants a person."""
    tool = ToolCall(db, data, 'signal')
    if tool.replay:
        return tool.replayed()
    if data.kind == 'opt_out':
        return await opt_out(tool)
    if not tool.closed():
        tool.hand_off('handed_off')
    return tool.answer(outcome('support', tool.language), end=True)


@router.post('/result', response_model=ToolReply, dependencies=[Depends(authenticate)])
def result(data: ToolRequest, db: Session = Depends(get_db)):
    """Report only what the courier operation ledger has verified."""
    tool = ToolCall(db, data, 'result')  # Always reread the ledger, since a retry may find a newer state.
    proposal = db.scalar(select(Proposal).where(
        Proposal.conversation_id == tool.conversation.id, Proposal.tenant_id == tool.call.tenant_id,
        Proposal.confirmation_status == 'confirmed').order_by(Proposal.revision.desc()).limit(1))
    status = None
    if proposal and proposal.action == 'reattempt':
        status = db.scalar(text("""SELECT status FROM tms_reattempts
            WHERE tenant_id=:tenant AND operation_id=CAST(:id AS uuid)"""),
            {'tenant': tool.call.tenant_id, 'id': proposal.id})
    elif proposal:
        status = db.scalar(select(TMSOperation.status).where(
            TMSOperation.tenant_id == tool.call.tenant_id, TMSOperation.proposal_id == proposal.id))
    if status in {'verified', 'observed_match'}:
        kind = {'reattempt': None, 'address': 'address_verified', 'payment-mode': 'prepaid_verified',
                'rto': 'return_verified'}[proposal.action]
        reply = outcome(kind, tool.language) if kind else VERIFIED.get(tool.language, VERIFIED['en'])
        return tool.answer(reply, state='verified')
    return tool.answer(outcome('uncertain', tool.language), state='unverified')


class CallbackMetadata(BaseModel):
    reference: str = Field(alias=CALL_REFERENCE, max_length=64)
    callback_token: str = Field(min_length=20, max_length=100, repr=False)


class CallbackConfig(BaseModel):
    metadata: CallbackMetadata


class OutcomeNotification(BaseModel):
    """Only routing fields are read. Transcript, summary, duration and agent variables are ignored."""
    attempt_id: str = Field(min_length=1, max_length=120)
    status: Literal['connected', 'no_answer', 'busy', 'failed']
    webhook_config: CallbackConfig


@router.post('/events')
def outcome_notification(data: OutcomeNotification, db: Session = Depends(get_db)):
    """Sarvam does not sign instant outbound deliveries, so a notification only triggers an authenticated read."""
    metadata = data.webhook_config.metadata
    call = db.scalar(select(VoiceCall).where(
        VoiceCall.id == metadata.reference, VoiceCall.mode == 'live',
        VoiceCall.callback_hash == digest(metadata.callback_token)))
    if call is None:
        raise HTTPException(401, 'Unknown call')
    lock_control(db, call.tenant_id)  # Taken first, as the worker does, so job and call locks cannot deadlock.
    db.refresh(call, with_for_update=True)
    key = digest(f'webhook:{data.attempt_id}:{data.status}')
    if not db.scalar(select(VoiceCallEvent.id).where(
            VoiceCallEvent.call_id == call.id, VoiceCallEvent.event_key == key)):
        append(db, call, key, f'notified_{data.status}')
        if call.settled_at is None and call.status not in TERMINAL:
            queue_check(db, call, utcnow())
    db.commit()
    return {'received': True}


