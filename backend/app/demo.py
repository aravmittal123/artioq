"""Public evaluation workspaces.

Each guest gets a private tenant filled with synthetic data. The recovery engine, policy checks and write ledger are the
real ones. Only the courier is simulated. The guest role is refused by every route that does not name it.
"""
import asyncio
import unicodedata
from datetime import datetime, timedelta, timezone
from secrets import token_hex
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, get_db
from app.demo_courier import PLAYED_PREFIX, DemoKey
from app.demo_data import ADDRESSES, ASKS, BRANDS, YES, courier_state, seed
from app.evaluator import finish_turn, latest_message, newest_at, recover_turn
from app.insights import case
from app.models import (Brand, Conversation, DemoCourierShipment, DemoWorkspace, Membership, Message, NDREvent, Proposal,
                        Shipment, Tenant, TimelineEvent, TMSOperation, User, VoiceCall, VoiceCallEvent, uid)
from app.recovery import INDIA_TIME, already_received, answers_current_offer
from app.recovery_copy import REMINDERS, opening
from app.recovery_intent import interpret
from app.security import current_user, issue_token
from app.tms import TMSError
from app.tms_reconciliation import reconcile_operation
from app.voice_simulator import Event as VoiceEvent, advance_call, episode_blockers
from app.web_security import Throttle

router = APIRouter(prefix='/api/v1/demo')
SESSION_HOURS = 3
MAX_WORKSPACES = 200
UNUSED_MINUTES = 20
MAX_SCENARIOS = 40
new_guests = Throttle(limit=12, seconds=600)
all_guests = Throttle(limit=60, seconds=600)
guest_turns = Throttle(limit=40, seconds=60)
resets = Throttle(limit=6, seconds=600)

# On a Saturday "tomorrow" is a Sunday, when the courier does not deliver.
DAY = {'en': ('tomorrow', 'on Monday'), 'hi': ('कल', 'सोमवार को'), 'hinglish': ('Kal', 'Monday ko'),
       'ta': ('நாளை', 'திங்கட்கிழமை')}
SLOT_ASK = {
    'evening': {'en': 'Please deliver {day} evening.', 'hi': '{day} शाम को भेज दीजिए।',
                'hinglish': '{day} shaam mein deliver kar dena.', 'ta': '{day} மாலை அனுப்புங்கள்.'},
    'morning': {'en': 'Please come {day} morning.', 'hi': '{day} सुबह आ जाइए।',
                'hinglish': '{day} subah aa jao.', 'ta': '{day} காலை வாருங்கள்.'},
    'cash': {'en': 'I will have the cash ready. Please come {day} morning.', 'hi': 'पैसे तैयार रखूँगा। {day} सुबह आ जाइए।',
             'hinglish': 'Cash ready rakhunga. {day} subah aa jao.', 'ta': 'பணம் தயாராக இருக்கும். {day} காலை வாருங்கள்.'},
}
NOT_ORDERED = {'en': 'I did not order this.', 'hi': 'मैंने यह ऑर्डर नहीं किया।', 'hinglish': 'Maine order nahi kiya.',
               'ta': 'நான் ஆர்டர் செய்யவில்லை.'}
SCENARIOS = {
    'unreachable': ('Customer unreachable', 'Nobody answered the door. Agree a new delivery slot.', 'CUSTOMER_NOT_REACHABLE'),
    'wrong_address': ('Wrong address', 'The courier could not find the address. Correct it and check the PIN code.', 'ADDRESS_ISSUE'),
    'reschedule': ('Delivery reschedule', 'The customer asked for a later day.', 'FUTURE_DELIVERY_REQUESTED'),
    'cod_not_ready': ('Cash not ready', 'The customer had no cash at the door.', 'COD_NOT_READY'),
    'refused': ('Parcel refused', 'The customer does not want the parcel. A return needs its own yes.', 'CUSTOMER_REFUSED'),
    'not_ordered': ('Did not order', 'The customer says they never ordered it.', 'CUSTOMER_REFUSED'),
    'prepaid': ('Switch to prepaid', 'The customer wants to pay online instead of in cash.', 'COD_NOT_READY'),
    'stop': ('STOP', 'The customer opts out. Contact ends at once and the courier is told.', 'CUSTOMER_NOT_REACHABLE'),
    'human': ('Ask for a person', 'The customer wants a human. Take over from the conversation workspace.', 'CUSTOMER_NOT_REACHABLE'),
    'lost_response': ('Lost courier response', 'The simulated courier saves the change, but its answer never arrives. '
                      'Artioq checks by reading and never sends the change twice.', 'CUSTOMER_NOT_REACHABLE'),
}

# Flows that can run without a visitor. The customer's words are the suggested replies, so nothing here is a real answer.
PLAYABLE = ('reschedule', 'wrong_address', 'cod_not_ready', 'prepaid', 'refused', 'stop', 'human')


def suggestions(scenario, language):
    today = datetime.now(INDIA_TIME).date()
    day = DAY[language][(today + timedelta(days=1)).weekday() == 6]
    slot = {key: words[language].format(day=day) for key, words in SLOT_ASK.items()}
    return {
        'unreachable': [slot['evening'], YES[language]], 'reschedule': [slot['morning'], YES[language]],
        'wrong_address': [ASKS['address'][language], YES[language]], 'cod_not_ready': [slot['cash'], YES[language]],
        'refused': [ASKS['rto'][language], YES[language]], 'not_ordered': [NOT_ORDERED[language], YES[language]],
        'prepaid': [ASKS['payment-mode'][language], YES[language]], 'stop': ['STOP'],
        'human': [ASKS['human'][language]], 'lost_response': [slot['evening'], YES[language]],
    }[scenario]


# Workspace lifecycle

WORKSPACE_DATA = (
    'DELETE FROM voice_call_events WHERE call_id IN (SELECT id FROM voice_calls WHERE tenant_id = ANY(:ids))',
    'DELETE FROM voice_calls WHERE tenant_id = ANY(:ids)',
    'DELETE FROM recovery_slots WHERE conversation_id IN (SELECT id FROM conversations WHERE tenant_id = ANY(:ids))',
    *(f'DELETE FROM {table} WHERE tenant_id = ANY(:ids)' for table in (
        'demo_courier', 'jobs', 'opt_outs', 'timeline_events', 'tms_operations', 'tms_reattempts', 'outcomes', 'messages',
        'proposals', 'conversations', 'ndr_events', 'shipments', 'brands')),
)


def _clear(db, tenant_ids):
    """Delete workspace rows. The ids come only from locked demo_workspaces rows, so no other tenant can be named."""
    for statement in WORKSPACE_DATA:
        db.execute(text(statement), {'ids': tenant_ids})


def purge(db, condition, limit=10):
    rows = db.execute(select(DemoWorkspace.tenant_id, DemoWorkspace.user_id).where(condition)
                      .order_by(DemoWorkspace.created_at).limit(limit).with_for_update(skip_locked=True)).all()
    if rows:
        ids = [row.tenant_id for row in rows]
        _clear(db, ids)
        for table in ('demo_workspaces', 'tenant_memberships'):
            db.execute(text(f'DELETE FROM {table} WHERE tenant_id = ANY(:ids)'), {'ids': ids})
        db.execute(text('DELETE FROM users WHERE id = ANY(:ids)'), {'ids': [row.user_id for row in rows]})
        db.execute(text('DELETE FROM tenants WHERE id = ANY(:ids)'), {'ids': ids})
    db.commit()
    return len(rows)


def purge_expired():
    with SessionLocal() as db:
        return purge(db, DemoWorkspace.expires_at < func.now(), limit=25)


class GuestStart(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(default='', max_length=40)
    # Checked for shape and then dropped. It identifies nobody and is never stored.
    email: str = Field(default='', max_length=254, pattern=r'^([^@\s]+@[^@\s]+\.[^@\s]+)?$')


def client_address(request):
    forwarded = request.headers.get('x-forwarded-for', '').split(',')[0].strip()
    return forwarded or (request.client.host if request.client else 'unknown')


@router.post('/session', status_code=201)
def start_session(data: GuestStart, request: Request, db: Session = Depends(get_db)):
    if not settings().enable_guest_demo:
        raise HTTPException(404, 'The guest demo is turned off')
    address = client_address(request)
    if new_guests.blocked(address) or all_guests.blocked('all'):
        raise HTTPException(429, 'Too many new demo workspaces. Try again in a few minutes.')
    new_guests.hit(address)
    all_guests.hit('all')
    purge(db, DemoWorkspace.expires_at < func.now())
    if db.scalar(select(func.count()).select_from(DemoWorkspace)) >= MAX_WORKSPACES:
        # Make room from workspaces nobody used, so a flood of empty ones cannot lock evaluators out.
        if not purge(db, DemoWorkspace.last_used_at.is_(None)
                     & (DemoWorkspace.created_at < func.now() - timedelta(minutes=UNUSED_MINUTES))):
            raise HTTPException(503, 'All demo workspaces are in use. Try again soon.')
    name = ''.join(char for char in unicodedata.normalize('NFKC', data.name)
                   if unicodedata.category(char)[0] != 'C').strip() or 'Guest'
    expires = datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)
    tenant = Tenant(name='Evaluation workspace', status='demo')
    # Not a password hash, so this account can never pass the password sign-in.
    user = User(email=f'guest-{token_hex(16)}@guest.invalid', password_hash='guest-no-password')
    db.add_all([tenant, user])
    db.flush()
    db.add(Membership(tenant_id=tenant.id, user_id=user.id, role='guest'))
    workspace = DemoWorkspace(tenant_id=tenant.id, user_id=user.id, display_name=name, expires_at=expires)
    db.add(workspace)
    db.flush()
    seed(db, tenant.id, user.id)
    db.commit()
    return {'access_token': issue_token(user.id, expires), 'token_type': 'bearer', 'expires_at': expires}


def guest(user: User = Depends(current_user), db: Session = Depends(get_db)) -> DemoWorkspace:
    workspace = db.scalar(select(DemoWorkspace).where(DemoWorkspace.user_id == user.id))
    if workspace is None:
        raise HTTPException(403, 'Only for guest workspaces')
    if workspace.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(401, 'This demo session has expired')
    return workspace


def acting(workspace: DemoWorkspace = Depends(guest)) -> DemoWorkspace:
    if guest_turns.blocked(workspace.tenant_id):
        raise HTTPException(429, 'Slow down a little and try again in a minute.')
    guest_turns.hit(workspace.tenant_id)
    return workspace


@router.post('/reset')
def reset(workspace: DemoWorkspace = Depends(guest), db: Session = Depends(get_db)):
    if resets.blocked(workspace.tenant_id):
        raise HTTPException(429, 'The demo was reset several times. Try again in a few minutes.')
    resets.hit(workspace.tenant_id)
    db.scalar(select(DemoWorkspace).where(DemoWorkspace.tenant_id == workspace.tenant_id).with_for_update())
    _clear(db, [workspace.tenant_id])
    seed(db, workspace.tenant_id, workspace.user_id)
    db.commit()
    return {'status': 'reset'}


# Customer scenarios

Language = Literal['en', 'hi', 'hinglish', 'ta']


class Start(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scenario: Literal[tuple(SCENARIOS)]
    language: Language = 'en'
    automatic: bool = False  # Artioq plays the customer too.


class Words(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=1, max_length=500)
    message_id: UUID | None = None  # The same message sent twice is answered once.
    proposal_id: UUID | None = None  # The offer on screen. When this field is present, a yes to any other offer confirms nothing.


@router.get('/scenarios')
def scenarios():
    return [{'id': key, 'title': title, 'summary': summary, 'reason': reason, 'automatic': key in PLAYABLE}
            for key, (title, summary, reason) in SCENARIOS.items()]


def new_case(db, workspace, reason, language, *, prefix='TRY', fault=None, played=None):
    """Add one failed delivery and its opening message, as a sync followed by outreach would."""
    made = db.scalar(select(func.count()).select_from(Shipment).where(
        Shipment.tenant_id == workspace.tenant_id, Shipment.awb.startswith('TRY')))
    if made >= MAX_SCENARIOS:
        raise HTTPException(429, 'This workspace has reached its scenario limit. Reset the demo to continue.')
    brand = db.scalar(select(Brand).where(Brand.tenant_id == workspace.tenant_id, Brand.name == BRANDS[0][0]))
    now = datetime.now(timezone.utc)
    awb = prefix + token_hex(4).upper()
    shipment = Shipment(id=uid(), tenant_id=workspace.tenant_id, brand_id=brand.id, awb=awb, status='NDR',
                        payment_mode='COD', preferred_language=language)
    event = NDREvent(id=uid(), tenant_id=workspace.tenant_id, shipment_id=shipment.id,
                     external_event_id=f'{awb}:{played}' if played else awb,
                     reason=reason, attempt=1, occurred_at=now - timedelta(minutes=90))
    conversation = Conversation(id=uid(), tenant_id=workspace.tenant_id, ndr_event_id=event.id, state='CONTACTED',
                                language=language)
    for row in (shipment, event, conversation):
        db.add(row)
        db.flush()
    db.add(DemoCourierShipment(tenant_id=workspace.tenant_id, awb=awb, fault=fault,
                               state=courier_state(awb, 'COD', ADDRESSES[0])))
    workspace.last_used_at = now
    return shipment, event, conversation, now


@router.post('/scenarios', status_code=201)
def start_scenario(data: Start, workspace: DemoWorkspace = Depends(acting), db: Session = Depends(get_db)):
    reason = SCENARIOS[data.scenario][2]
    if data.automatic and data.scenario not in PLAYABLE:
        raise HTTPException(422, 'This scenario needs a person')
    _, event, conversation, now = new_case(db, workspace, reason, data.language,
                                           fault='lost_response' if data.scenario == 'lost_response' else None,
                                           **({'prefix': PLAYED_PREFIX, 'played': data.scenario} if data.automatic else {}))
    db.add(Message(tenant_id=workspace.tenant_id, conversation_id=conversation.id, actor='agent', channel='simulator',
                   protected_text=opening(reason, data.language), created_at=now))
    db.commit()
    return {'event_id': event.id, 'conversation_id': conversation.id,
            'suggestions': suggestions(data.scenario, data.language),
            'replies': {language: suggestions(data.scenario, language) for language in DAY}, 'case': case(db, workspace.tenant_id, event.id)}


RUNS = text("""
SELECT e.id AS event_id, split_part(e.external_event_id, ':', 2) AS scenario, c.language, d.writes AS courier_changes,
    talk.started_at, talk.replies,
    CASE WHEN c.state = 'OPTED_OUT' THEN 'stopped' WHEN done.action = 'rto' THEN 'return_verified'
        WHEN done.action IS NOT NULL THEN 'change_verified'
        WHEN c.state = 'HUMAN_OWNED' OR asked.conversation_id IS NOT NULL THEN 'person' ELSE 'unfinished' END AS result,
    extract(epoch FROM steps.last_at - talk.started_at)::float8 AS seconds
FROM demo_courier d JOIN shipments s ON s.tenant_id = d.tenant_id AND s.awb = d.awb
JOIN ndr_events e ON e.shipment_id = s.id AND e.tenant_id = d.tenant_id
JOIN conversations c ON c.ndr_event_id = e.id AND c.tenant_id = d.tenant_id
JOIN LATERAL (SELECT min(created_at) AS started_at, count(*) FILTER (WHERE actor = 'customer') AS replies
    FROM messages WHERE conversation_id = c.id) talk ON true
LEFT JOIN LATERAL (SELECT max(created_at) AS last_at FROM timeline_events
    WHERE tenant_id = d.tenant_id AND shipment_id = s.id AND event_type <> 'ownership_changed') steps ON true
LEFT JOIN LATERAL (SELECT p.action FROM proposals p
    LEFT JOIN tms_reattempts r ON r.operation_id::text = p.id AND r.tenant_id = p.tenant_id
    LEFT JOIN tms_operations o ON o.proposal_id = p.id AND o.tenant_id = p.tenant_id
    WHERE p.conversation_id = c.id AND coalesce(r.status, o.status) IN ('verified', 'observed_match') LIMIT 1) done ON true
LEFT JOIN (SELECT DISTINCT conversation_id FROM outcomes WHERE resolution = 'human_request') asked ON asked.conversation_id = c.id
WHERE d.tenant_id = :tenant AND d.awb LIKE :played ORDER BY talk.started_at DESC, e.id"""
)


@router.get('/simulations')
def simulations(workspace: DemoWorkspace = Depends(guest), db: Session = Depends(get_db)):
    """Automatic runs only. Every other count in the workspace leaves them out."""
    rows = [dict(row) for row in db.execute(RUNS, {'tenant': workspace.tenant_id, 'played': PLAYED_PREFIX + '%'}).mappings()]
    count = lambda result: sum(row['result'] == result for row in rows)
    return {'runs': rows, 'totals': {'runs': len(rows), 'simulated_replies': sum(row['replies'] for row in rows),
                                    **{key: count(key) for key in ('change_verified', 'return_verified', 'stopped', 'person', 'unfinished')}}}


def understood(words):
    value = interpret(words)
    return {'intent': value.primary, 'also': value.secondary, 'ruled_out': value.negated, 'language': value.language,
            'slot': value.slot, 'pincode': value.pincode[:3] + '•••' if value.pincode else None,
            'needs_clarification': value.needs_clarification}


@router.post('/conversations/{conversation_id}/messages')
def customer_message(conversation_id: UUID, data: Words, workspace: DemoWorkspace = Depends(acting),
                     db: Session = Depends(get_db)):
    # A plain route runs in a worker thread, so waiting for the row lock cannot stop the event loop.
    words = data.text.strip()
    if not words:
        raise HTTPException(422, 'Write a reply first')
    tenant_id = workspace.tenant_id
    workspace.last_used_at = datetime.now(timezone.utc)
    db.commit()
    conversation = db.scalar(select(Conversation).where(
        Conversation.id == str(conversation_id), Conversation.tenant_id == tenant_id).with_for_update())
    if conversation is None:
        raise HTTPException(404, 'Conversation not found')
    event = db.get(NDREvent, conversation.ndr_event_id)
    shipment = db.get(Shipment, event.shipment_id)
    if already_received(db, conversation, data.message_id):
        return {'reply': None, 'decision': 'DUPLICATE', 'verified': False, 'understood': understood(words),
                'case': case(db, tenant_id, event.id)}
    stopped, since = conversation.state == 'OPTED_OUT', newest_at(db, conversation)
    seen = 'proposal_id' not in data.model_fields_set or answers_current_offer(db, conversation, data.proposal_id)
    result = asyncio.run(recover_turn(db, conversation, event, shipment, DemoKey(tenant_id), words, channel='chat',
                                      confirmable=seen, message_id=data.message_id))
    if not stopped:
        # A guest reads their own words, so the transcript keeps them. Those of an automatic run are stored as simulated.
        finish_turn(db, conversation, result, 'chat', since, words,
                    spoken_as='simulator' if shipment.awb.startswith(PLAYED_PREFIX) else None)
    db.commit()
    return {'reply': result.reply, 'decision': result.decision, 'verified': result.verified,
            'understood': understood(words), 'case': case(db, tenant_id, event.id)}


@router.post('/conversations/{conversation_id}/check-courier')
def check_courier(conversation_id: UUID, workspace: DemoWorkspace = Depends(acting), db: Session = Depends(get_db)):
    """Run the normal read-only reconciliation now instead of waiting for its scheduled job."""
    tenant_id = workspace.tenant_id
    conversation = db.scalar(select(Conversation).where(
        Conversation.id == str(conversation_id), Conversation.tenant_id == tenant_id))
    if conversation is None:
        raise HTTPException(404, 'Conversation not found')
    waiting = [('reattempt', row) for row in db.scalars(text("""SELECT r.operation_id FROM tms_reattempts r
        JOIN proposals p ON p.id = r.operation_id::text AND p.tenant_id = r.tenant_id
        WHERE r.tenant_id = :tenant AND p.conversation_id = :conversation AND r.status = 'uncertain'"""),
        {'tenant': tenant_id, 'conversation': conversation.id})]
    waiting += [('action', row) for row in db.scalars(select(TMSOperation.proposal_id).join(
        Proposal, Proposal.id == TMSOperation.proposal_id).where(
        TMSOperation.tenant_id == tenant_id, Proposal.conversation_id == conversation.id, TMSOperation.status == 'uncertain'))]
    if not waiting:
        raise HTTPException(409, 'No courier update is waiting for a check')
    event_id = conversation.ndr_event_id
    db.commit()
    try:
        settled = [asyncio.run(reconcile_operation(tenant_id, {'ledger': ledger, 'operation_id': str(row)}))
                   for ledger, row in waiting]
    except TMSError:
        raise HTTPException(503, 'The simulated courier did not answer') from None
    db.expire_all()
    return {'settled': all(settled), 'case': case(db, tenant_id, event_id)}


# Voice simulation. There is no provider, number, audio or credit behind these routes.

class VoiceStart(BaseModel):
    model_config = ConfigDict(extra='forbid')
    language: Language = 'en'


def voice_view(db, call):
    messages = db.scalars(select(Message).where(
        Message.conversation_id == call.conversation_id, Message.tenant_id == call.tenant_id,
    ).order_by(Message.created_at, Message.id))
    events = db.scalars(select(VoiceCallEvent).where(VoiceCallEvent.call_id == call.id)
                        .order_by(VoiceCallEvent.created_at, VoiceCallEvent.id))
    language, state = db.execute(select(Conversation.language, Conversation.state).where(
        Conversation.id == call.conversation_id)).one()
    awb = db.scalar(select(Shipment.awb).join(NDREvent, NDREvent.shipment_id == Shipment.id).join(
        Conversation, Conversation.ndr_event_id == NDREvent.id).where(Conversation.id == call.conversation_id))
    return {'id': call.id, 'mode': 'simulator', 'status': call.status, 'awb': awb, 'language': language,
            'conversation_state': state, 'offer_presented': call.presented_proposal_id is not None,
            'created_at': call.created_at, 'answered_at': call.answered_at, 'ended_at': call.ended_at,
            'messages': [{'id': m.id, 'actor': m.actor, 'channel': m.channel, 'text': m.protected_text, 'at': m.created_at}
                         for m in messages],
            'events': [{'kind': e.kind, 'at': e.created_at} for e in events]}


@router.get('/voice/calls')
def voice_calls(workspace: DemoWorkspace = Depends(guest), db: Session = Depends(get_db)):
    calls = db.scalars(select(VoiceCall).where(VoiceCall.tenant_id == workspace.tenant_id, VoiceCall.mode == 'simulator')
                       .order_by(VoiceCall.created_at.desc()).limit(20)).all()
    return [voice_view(db, call) for call in calls]


@router.post('/voice/calls', status_code=201)
def start_voice(data: VoiceStart, workspace: DemoWorkspace = Depends(acting), db: Session = Depends(get_db)):
    """Create a case that has already had its message and reminder, then place a simulated call."""
    shipment, _, conversation, now = new_case(db, workspace, 'CUSTOMER_NOT_REACHABLE', data.language, prefix='TRYV')
    for minutes, words in ((80, opening('CUSTOMER_NOT_REACHABLE', data.language)), (55, REMINDERS[data.language])):
        db.add(Message(tenant_id=workspace.tenant_id, conversation_id=conversation.id, actor='agent', channel='simulator',
                       protected_text=words, created_at=now - timedelta(minutes=minutes)))
    db.add(TimelineEvent(tenant_id=workspace.tenant_id, shipment_id=shipment.id, event_type='simulated_reminder',
                         created_at=now - timedelta(minutes=55),
                         metadata_json={'conversation_id': conversation.id, 'status': 'recorded'}))
    db.flush()
    reasons, _ = episode_blockers(db, conversation, shipment)
    if reasons:
        raise HTTPException(409, 'This case cannot be called: ' + ', '.join(reasons))
    call = VoiceCall(tenant_id=workspace.tenant_id, conversation_id=conversation.id, authorized_by=workspace.user_id,
                     status='accepted', mode='simulator', scheduled_at=now, language=data.language)
    db.add(call)
    db.flush()
    db.add(VoiceCallEvent(call_id=call.id, event_key='dispatch', kind='accepted'))
    db.commit()
    return {**voice_view(db, call), 'suggestions': suggestions('unreachable', data.language)}


@router.post('/voice/calls/{call_id}/events')
def voice_event(call_id: UUID, data: VoiceEvent, workspace: DemoWorkspace = Depends(acting), db: Session = Depends(get_db)):
    tenant_id = workspace.tenant_id
    if data.transcript and len(data.transcript) > 500:
        raise HTTPException(422, 'That is too long for one spoken turn')
    newest = db.scalar(select(func.max(Message.created_at)).join(
        VoiceCall, VoiceCall.conversation_id == Message.conversation_id).where(
        VoiceCall.id == str(call_id), VoiceCall.tenant_id == tenant_id))
    result = advance_call(db, tenant_id, call_id, data)
    call = db.scalar(select(VoiceCall).where(VoiceCall.id == str(call_id), VoiceCall.tenant_id == tenant_id))
    if data.kind == 'final':
        conversation = db.get(Conversation, call.conversation_id)
        if spoken := latest_message(db, conversation, 'customer', after=newest):
            spoken.protected_text = data.transcript.strip()
            db.flush()
        if result.get('reply') and db.scalar(select(Message.actor).where(
                Message.conversation_id == conversation.id).order_by(Message.created_at.desc(), Message.id.desc()).limit(1)) == 'customer':
            db.add(Message(tenant_id=tenant_id, conversation_id=conversation.id, actor='agent', channel='voice',
                           protected_text=result['reply']))
        db.commit()
    return {**voice_view(db, call), 'reply': result.get('reply')}
