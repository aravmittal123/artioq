"""Tenant-scoped read models and operator messaging for the console."""
from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Literal
from datetime import date, datetime, time, timedelta
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, and_, bindparam, exists, func, literal_column, not_, or_, select, text
from sqlalchemy.orm import Session

from app import telegram_chat
from app.db import get_db
from app.config import settings
from app.demo_courier import NOT_OPERATIONAL, WEB_TEST_EVENT
from app.models import Brand, Conversation, Message, MessageDelivery, NDREvent, Outcome, Proposal, Shipment, TelegramLink, TimelineEvent, TMSOperation, User
from app.recovery import INDIA_TIME, blocked
from app.security import CONSOLE, current_user, require_membership

router = APIRouter(prefix='/api/v1/tenants/{tenant_id}/operations')


@router.get('/overview')
def overview(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    parcels = select(TelegramLink.shipment_id).where(TelegramLink.tenant_id == tenant_id).union_all(
        select(TimelineEvent.shipment_id).where(TimelineEvent.tenant_id == tenant_id, TimelineEvent.event_type == WEB_TEST_EVENT))
    tested = select(Conversation.id).join(NDREvent, NDREvent.id == Conversation.ndr_event_id).where(
        Conversation.tenant_id == tenant_id, NDREvent.shipment_id.in_(parcels))
    counts = dict(db.execute(select(Conversation.state, func.count()).where(
        Conversation.tenant_id == tenant_id, Conversation.id.not_in(tested)).group_by(Conversation.state)).all())
    events = and_(NDREvent.tenant_id == tenant_id, NDREvent.shipment_id.not_in(parcels))
    total = db.scalar(select(func.count()).select_from(NDREvent).where(events))
    reasons = dict(db.execute(select(NDREvent.reason, func.count()).where(events).group_by(NDREvent.reason)).all())
    trend = db.execute(text("""WITH days AS (
        SELECT generate_series(current_date - 6, current_date, interval '1 day')::date AS day
    ), tab AS (
        SELECT (created_at AT TIME ZONE 'UTC')::date AS day, count(*) AS count
        FROM timeline_events WHERE tenant_id=:tenant AND event_type='tms_operation'
          AND metadata_json->>'status' IN ('verified','observed_match')
          AND shipment_id NOT IN (SELECT shipment_id FROM telegram_links WHERE tenant_id=:tenant)
          AND shipment_id NOT IN (SELECT shipment_id FROM timeline_events WHERE tenant_id=:tenant AND event_type=:web_test)
          AND created_at >= current_date - 6 GROUP BY 1
    )
    SELECT days.day, coalesce(tab.count,0) AS count
    FROM days LEFT JOIN tab USING (day) ORDER BY days.day"""), {'tenant': tenant_id, 'web_test': WEB_TEST_EVENT}).mappings().all()
    recovery = db.execute(text("""WITH tested AS (
        SELECT conversation_id FROM telegram_links WHERE tenant_id = :tenant
        UNION ALL
        SELECT c.id FROM timeline_events t JOIN ndr_events e ON e.shipment_id = t.shipment_id
        JOIN conversations c ON c.ndr_event_id = e.id WHERE t.tenant_id = :tenant AND t.event_type = :web_test
    ), verified AS (
        SELECT p.conversation_id, min(r.updated_at) AS at FROM tms_reattempts r
        JOIN proposals p ON p.id = r.operation_id::text AND p.tenant_id = r.tenant_id
        WHERE r.tenant_id = :tenant AND r.status IN ('verified','observed_match') GROUP BY 1
        UNION ALL
        SELECT p.conversation_id, min(t.created_at) FROM tms_operations o
        JOIN proposals p ON p.id = o.proposal_id AND p.tenant_id = o.tenant_id AND p.action <> 'rto'
        JOIN timeline_events t ON t.tenant_id = o.tenant_id AND t.event_type = 'tms_operation'
          AND t.metadata_json->>'operation_id' = p.id AND t.metadata_json->>'status' IN ('verified','observed_match')
        WHERE o.tenant_id = :tenant AND o.status IN ('verified','observed_match') GROUP BY 1
    ), rescued AS (SELECT conversation_id, min(at) AS at FROM verified
        WHERE conversation_id NOT IN (SELECT conversation_id FROM tested) GROUP BY 1),
    contacted AS (
        SELECT conversation_id, min(at) AS at FROM (
            SELECT conversation_id, created_at AS at FROM messages
            WHERE tenant_id = :tenant AND actor = 'customer' AND channel <> 'voice'
            UNION ALL
            SELECT conversation_id, answered_at FROM voice_calls
            WHERE tenant_id = :tenant AND mode = 'live' AND dispatched_at IS NOT NULL AND answered_at IS NOT NULL
        ) reached WHERE conversation_id NOT IN (SELECT conversation_id FROM tested) GROUP BY 1
    )
    SELECT (SELECT count(*) FROM contacted) AS contacted, (SELECT count(*) FROM rescued) AS rescued,
        (SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM rescued.at - contacted.at) / 60)
         FROM rescued JOIN contacted USING (conversation_id)) AS median_minutes,
        (SELECT coalesce(sum(settled_paise), 0) FROM voice_calls
         WHERE tenant_id = :tenant AND mode = 'live'
           AND conversation_id NOT IN (SELECT conversation_id FROM tested)) AS call_cost_paise"""), {'tenant': tenant_id, 'web_test': WEB_TEST_EVENT}).mappings().one()
    share = lambda value: round(100 * value / recovery['contacted'], 1) if recovery['contacted'] else None
    return {'contacted': recovery['contacted'], 'rescued': recovery['rescued'], 'rescued_percent': share(recovery['rescued']),
            'resolved_percent': share(counts.get('RESOLVED', 0)),
            'median_minutes_to_rescue': (round(float(recovery['median_minutes']), 1)
                                         if recovery['median_minutes'] is not None else None),
            'call_cost_per_rescue_paise': (round(int(recovery['call_cost_paise']) / recovery['rescued'])
                                           if recovery['rescued'] else None),
            'events': total, 'conversations': sum(counts.values()), 'resolved': counts.get('RESOLVED', 0),
            'needs_attention': sum(counts.get(state, 0) for state in ('NEEDS_REVIEW', 'HUMAN_OWNED')),
            'states': counts, 'reasons': reasons, 'trend': [dict(row) for row in trend]}


@router.get('/capabilities')
def capabilities(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    from app.voice_simulator import enabled as voice_simulator_enabled

    config = settings()
    observations = db.execute(text("""SELECT component,status,observed_at,
        observed_at < clock_timestamp() - interval '10 minutes' AS stale FROM console_health""")).mappings()
    return {'observations': {row['component']: {'status': 'stale' if row['stale'] else row['status'],
                                               'observed_at': row['observed_at']} for row in observations},
            'ai_clarification_configured': bool(config.enable_nvidia_clarification and config.nvidia_model
                                              and config.nvidia_api_key.get_secret_value()),
            'voice_simulator_enabled': voice_simulator_enabled(),
            'messaging_channel': 'web_chat', 'outreach_mode': 'simulator' if config.enable_outreach_simulator else 'disabled'}


def event_rows(tenant_id):
    return select(NDREvent, Shipment, Conversation, Brand.name).join(
        Shipment, and_(Shipment.id == NDREvent.shipment_id, Shipment.tenant_id == tenant_id),
    ).outerjoin(Conversation, and_(Conversation.ndr_event_id == NDREvent.id, Conversation.tenant_id == tenant_id)
    ).outerjoin(Brand, and_(Brand.id == Shipment.brand_id, Brand.tenant_id == tenant_id)
    ).where(NDREvent.tenant_id == tenant_id)


def summary(event, shipment, conversation, brand):
    return {'event_id': event.id, 'shipment_id': shipment.id, 'awb': shipment.awb, 'brand': brand,
            'reason': event.reason, 'occurred_at': event.occurred_at, 'attempt': event.attempt,
            'payment_mode': shipment.payment_mode, 'shipment_status': shipment.status,
            'conversation_id': conversation.id if conversation else None,
            'state': conversation.state if conversation else 'NEW',
            'owner': conversation.owner if conversation else None,
            'language': conversation.language if conversation else None}


OPEN = ('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION')

# Only the simulator has written to this customer. Nothing was sent, no chat reply came and no genuine call was placed.
SIMULATED_ONLY = """(EXISTS (SELECT 1 FROM messages x WHERE x.conversation_id = {conversation} AND x.actor IN ('agent', 'operator'))
    AND NOT EXISTS (SELECT 1 FROM messages x WHERE x.conversation_id = {conversation} AND x.channel NOT IN ('simulator', 'voice'))
    AND NOT EXISTS (SELECT 1 FROM voice_calls v WHERE v.conversation_id = {conversation} AND v.mode = 'live'
        AND v.dispatched_at IS NOT NULL))"""
simulated_only = literal_column(SIMULATED_ONLY.format(conversation='conversations.id'), Boolean)


def courier_change(tenant_id, *statuses):
    """A courier change for this conversation has one of these results."""
    return or_(
        exists(select(TMSOperation.id).join(Proposal, Proposal.id == TMSOperation.proposal_id).where(
            TMSOperation.tenant_id == tenant_id, Proposal.conversation_id == Conversation.id,
            TMSOperation.status.in_(statuses)).correlate(Conversation)),
        text("""EXISTS (SELECT 1 FROM tms_reattempts r JOIN proposals p ON p.id = r.operation_id::text
            WHERE r.tenant_id = ndr_events.tenant_id AND p.conversation_id = conversations.id
              AND r.status = ANY(:change_statuses))""").bindparams(
            bindparam('change_statuses', list(statuses), unique=True)))


def verified_change(tenant_id):
    """The courier's record shows a change for this conversation."""
    return courier_change(tenant_id, 'verified', 'observed_match')


def attention(tenant_id):
    return or_(Conversation.state.in_(('NEEDS_REVIEW', 'HUMAN_OWNED')), and_(
        Conversation.state.in_(OPEN), exists(select(Outcome.id).where(
            Outcome.tenant_id == tenant_id, Outcome.conversation_id == Conversation.id,
            Outcome.resolution == 'human_request').correlate(Conversation))))


VIEWS = {
    'new': lambda tenant_id: Conversation.id.is_(None),
    'awaiting': lambda tenant_id: and_(Conversation.owner == 'AI', Conversation.state.in_(OPEN), not_(simulated_only)),
    'simulated': lambda tenant_id: and_(Conversation.owner == 'AI', Conversation.state.in_(OPEN), simulated_only),
    'attention': attention,
    'verified': verified_change,
    'closed': lambda tenant_id: Conversation.state.in_(('RESOLVED', 'OPTED_OUT', 'CLOSED_REFUSED')),
}


@router.get('/queue')
def queue(tenant_id: str, q: str = Query('', max_length=100), state: str = Query('', max_length=40),
          reason: str = Query('', max_length=80), offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
          conversations: bool = False, sort: Literal['newest', 'oldest'] = 'newest',
          brand: str = Query('', max_length=120), owner: Literal['', 'AI', 'HUMAN', 'unassigned'] = '',
          channel: Literal['', 'chat', 'voice', 'simulator', 'evaluator'] = '',
          language: Literal['', 'en', 'hi', 'hinglish', 'ta'] = '',
          from_date: date | None = None, to_date: date | None = None,
          view: Literal['', 'new', 'simulated', 'awaiting', 'attention', 'verified', 'closed'] = '',
          user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    query = event_rows(tenant_id).where(not_(literal_column(NOT_OPERATIONAL.format(shipment='shipments'), Boolean)))
    if conversations:
        query = query.where(Conversation.id.is_not(None))
    if q.strip():
        query = query.where(or_(Shipment.awb.icontains(q.strip(), autoescape=True),
                                Brand.name.icontains(q.strip(), autoescape=True)))
    if view:
        query = query.where(VIEWS[view](tenant_id))
    if state:
        query = query.where(func.coalesce(Conversation.state, 'NEW') == state)
    if reason:
        query = query.where(NDREvent.reason == reason)
    if brand:
        query = query.where(Brand.name == brand)
    if owner:
        query = query.where(Conversation.owner.is_(None) if owner == 'unassigned' else Conversation.owner == owner)
    if language:
        query = query.where(Conversation.language == language)
    if channel:
        query = query.where(select(Message.id).where(Message.tenant_id == tenant_id,
            Message.conversation_id == Conversation.id, Message.channel == channel).exists())
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, 'Invalid date range')
    if from_date:
        query = query.where(NDREvent.occurred_at >= datetime.combine(from_date, time.min, INDIA_TIME))
    if to_date and to_date != date.max:
        query = query.where(NDREvent.occurred_at < datetime.combine(to_date + timedelta(days=1), time.min, INDIA_TIME))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    order = (NDREvent.occurred_at.desc(), NDREvent.id.desc()) if sort == 'newest' else (
        NDREvent.occurred_at, NDREvent.id)
    rows = db.execute(query.add_columns(verified_change(tenant_id).label('verified'), attention(tenant_id).label('attention'),
                                        courier_change(tenant_id, 'uncertain').label('uncertain'),
                                        simulated_only.label('simulated'))
                      .order_by(*order).offset(offset).limit(limit))
    return {'total': total, 'items': [{**summary(*row[:4]), 'verified': row.verified, 'attention': bool(row.attention),
                                       'uncertain': row.uncertain, 'simulated': row.simulated}
                                      for row in rows]}


@router.get('/queue/{event_id}')
def read_detail(tenant_id: str, event_id: str, message_offset: int = Query(0, ge=0),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    return detail(db, tenant_id, event_id, message_offset)


def detail(db, tenant_id, event_id, message_offset=0):
    row = db.execute(event_rows(tenant_id).where(NDREvent.id == event_id)).one_or_none()
    if not row:
        raise HTTPException(404, 'NDR event not found')
    event, shipment, conversation, _ = row
    result = summary(*row)
    result.update(messages=[], has_older_messages=False, proposal=None, opted_out=blocked(db, tenant_id, shipment.id))
    if conversation:
        messages = db.scalars(select(Message).where(
            Message.tenant_id == tenant_id, Message.conversation_id == conversation.id,
        ).order_by(Message.created_at.desc(), Message.id.desc()).offset(message_offset).limit(51)).all()
        result['has_older_messages'] = len(messages) > 50
        delivered = dict(db.execute(select(MessageDelivery.message_id, MessageDelivery.status).where(
            MessageDelivery.tenant_id == tenant_id, MessageDelivery.message_id.in_([m.id for m in messages]))).all())
        result['messages'] = [{'id': m.id, 'actor': m.actor, 'channel': m.channel, 'delivery': delivered.get(m.id),
                               'text': m.protected_text, 'at': m.created_at} for m in reversed(messages[:50])]
        proposal = db.scalar(select(Proposal).where(
            Proposal.tenant_id == tenant_id, Proposal.conversation_id == conversation.id,
            Proposal.revision == conversation.revision))
        if proposal:
            if proposal.action == 'reattempt':
                status = db.scalar(text("""SELECT status FROM tms_reattempts
                    WHERE tenant_id=:tenant AND operation_id=CAST(:id AS uuid)"""),
                    {'tenant': tenant_id, 'id': proposal.id})
            else:
                status = db.scalar(select(TMSOperation.status).where(
                    TMSOperation.tenant_id == tenant_id, TMSOperation.proposal_id == proposal.id))
            result['proposal'] = {'id': proposal.id, 'action': proposal.action,
                                  'confirmation': proposal.confirmation_status, 'operation': status}
    return result


class OperatorMessage(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.post('/conversations/{conversation_id}/messages', status_code=201)
def message(tenant_id: str, conversation_id: str, data: OperatorMessage,
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    row = db.execute(select(Conversation, NDREvent).join(
        NDREvent, and_(NDREvent.id == Conversation.ndr_event_id, NDREvent.tenant_id == tenant_id)
    ).where(Conversation.id == conversation_id, Conversation.tenant_id == tenant_id)
      .with_for_update(of=Conversation)).one_or_none()
    if not row:
        raise HTTPException(404, 'Conversation not found')
    conversation, event = row
    db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:shipment))'), {'shipment': event.shipment_id})
    if conversation.state != 'HUMAN_OWNED' or conversation.owner != 'HUMAN' or blocked(db, tenant_id, event.shipment_id):
        raise HTTPException(409, 'Operator messaging requires human control and active contact permission')
    cleaned = data.text.strip()
    if not cleaned:
        raise HTTPException(422, 'Message cannot be empty')
    entry = Message(tenant_id=tenant_id, conversation_id=conversation.id, actor='operator',
                    channel='chat', protected_text=cleaned)
    db.add(entry)
    outgoing = telegram_chat.queue_reply(db, conversation, entry, cleaned)
    db.add(TimelineEvent(tenant_id=tenant_id, shipment_id=event.shipment_id,
                         event_type='operator_message', metadata_json={'conversation_id': conversation.id,
                                                                      'actor_id': user.id}))
    db.commit()
    telegram_chat.dispatch(outgoing)
    return {'id': entry.id}
