"""Read-only recovery analytics, the conversation inbox and the shipment journey."""
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.brand_policy import BrandPolicy, shipment_policy
from app.db import get_db
from app.demo_courier import NOT_OPERATIONAL, PLAYED, PLAYED_PREFIX, TELEGRAM_TEST, WEB_TEST, WEB_TEST_EVENT, is_demo
from app.models import Brand, DemoCourierShipment, Message, NDREvent, Proposal, TelegramLink, TimelineEvent, User
from app.operations import SIMULATED_ONLY, detail
from app.recovery import INDIA_TIME, courier_kind, is_web_test
from app.security import CONSOLE, current_user, require_membership

router = APIRouter(prefix='/api/v1/tenants/{tenant_id}/operations')

# From the competition brief: two-way freight for one returned parcel.
RTO_COST_RUPEES = (150, 200)

# "contacted" needs a customer who replied in chat or answered a genuine call. A simulated message reaches nobody.
# One row for each failed delivery in the range. "verified" needs the courier's own record, never the customer's yes alone.
# Automatic guest runs simulate the customer, and channel tests use a tester, so they are left out here.
SCOPE = """
WITH played AS MATERIALIZED (
    SELECT c.id AS conversation_id FROM shipments s JOIN ndr_events e ON e.shipment_id = s.id AND e.tenant_id = s.tenant_id
    JOIN conversations c ON c.ndr_event_id = e.id AND c.tenant_id = s.tenant_id
    WHERE s.tenant_id = :tenant AND """ + NOT_OPERATIONAL.format(shipment='s') + """
), writes AS (
    SELECT p.conversation_id, 'reattempt' AS action, r.status, r.updated_at AS at
    FROM tms_reattempts r JOIN proposals p ON p.id = r.operation_id::text AND p.tenant_id = r.tenant_id
    WHERE r.tenant_id = :tenant
    UNION ALL
    SELECT p.conversation_id, p.action, o.status, (SELECT min(t.created_at) FROM timeline_events t
        WHERE t.tenant_id = o.tenant_id AND t.event_type = 'tms_operation' AND t.metadata_json->>'operation_id' = p.id
          AND t.metadata_json->>'status' = o.status)
    FROM tms_operations o JOIN proposals p ON p.id = o.proposal_id AND p.tenant_id = o.tenant_id
    WHERE o.tenant_id = :tenant
), change AS (
    SELECT DISTINCT ON (conversation_id) conversation_id, action, at FROM writes
    WHERE status IN ('verified', 'observed_match') ORDER BY conversation_id, at DESC NULLS LAST
), doubt AS (
    SELECT DISTINCT conversation_id FROM writes WHERE status = 'uncertain'
), talk AS (
    SELECT conversation_id, bool_or(actor IN ('agent', 'operator')) AS messaged,
        bool_or(actor IN ('agent', 'operator') AND channel NOT IN ('simulator', 'voice')) AS written,
        min(created_at) FILTER (WHERE actor = 'customer' AND channel <> 'voice') AS replied_at
    FROM messages WHERE tenant_id = :tenant GROUP BY 1
), dialled AS (
    SELECT conversation_id, min(answered_at) AS answered_at FROM voice_calls
    WHERE tenant_id = :tenant AND mode = 'live' AND dispatched_at IS NOT NULL GROUP BY 1
), reach AS (
    SELECT talk.conversation_id, talk.messaged, talk.replied_at, least(talk.replied_at, dialled.answered_at) AS contacted_at,
        talk.messaged AND NOT talk.written AND talk.replied_at IS NULL AND dialled.conversation_id IS NULL AS simulated
    FROM talk LEFT JOIN dialled USING (conversation_id)
), agreed AS (
    SELECT DISTINCT conversation_id FROM proposals WHERE tenant_id = :tenant AND confirmation_status = 'confirmed'
), asked AS (
    SELECT DISTINCT conversation_id FROM outcomes WHERE tenant_id = :tenant AND resolution = 'human_request'
), scope AS MATERIALIZED (
    SELECT e.id, e.shipment_id, e.reason, (e.occurred_at AT TIME ZONE 'Asia/Kolkata')::date AS day,
        coalesce(b.name, 'Unknown') AS brand, c.id AS conversation_id, c.state, c.owner, c.language,
        coalesce(reach.messaged, false) AS messaged, coalesce(reach.simulated, false) AS simulated,
        reach.contacted_at, reach.contacted_at IS NOT NULL AS contacted, reach.replied_at IS NOT NULL AS responded,
        reach.contacted_at IS NOT NULL AND agreed.conversation_id IS NOT NULL AS confirmed,
        change.action, change.at AS changed_at, change.conversation_id IS NOT NULL AS verified,
        doubt.conversation_id IS NOT NULL AS uncertain,
        coalesce(c.state IN ('NEEDS_REVIEW', 'HUMAN_OWNED')
            OR (asked.conversation_id IS NOT NULL AND c.state IN ('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION')), false) AS attention
    FROM ndr_events e JOIN shipments s ON s.id = e.shipment_id AND s.tenant_id = e.tenant_id
    LEFT JOIN brands b ON b.id = s.brand_id AND b.tenant_id = e.tenant_id
    LEFT JOIN conversations c ON c.ndr_event_id = e.id AND c.tenant_id = e.tenant_id
    LEFT JOIN reach ON reach.conversation_id = c.id LEFT JOIN agreed ON agreed.conversation_id = c.id
    LEFT JOIN asked ON asked.conversation_id = c.id LEFT JOIN change ON change.conversation_id = c.id
    LEFT JOIN doubt ON doubt.conversation_id = c.id
    WHERE e.tenant_id = :tenant AND e.occurred_at >= :start AND e.occurred_at < :end
        AND NOT EXISTS (SELECT 1 FROM played WHERE played.conversation_id = c.id)
)"""

TOTALS = """(SELECT json_build_object(
    'events', count(*), 'shipments', count(DISTINCT shipment_id),
    'messaged', count(DISTINCT shipment_id) FILTER (WHERE messaged OR contacted),
    'simulated', count(DISTINCT shipment_id) FILTER (WHERE simulated
        AND shipment_id NOT IN (SELECT shipment_id FROM scope WHERE contacted)),
    'contacted', count(DISTINCT shipment_id) FILTER (WHERE contacted),
    'responded', count(DISTINCT shipment_id) FILTER (WHERE responded),
    'confirmed', count(DISTINCT shipment_id) FILTER (WHERE confirmed),
    'verified', count(DISTINCT shipment_id) FILTER (WHERE confirmed AND verified),
    'resolved', count(DISTINCT shipment_id) FILTER (WHERE verified),
    'rescued', count(DISTINCT shipment_id) FILTER (WHERE verified AND action <> 'rto'),
    'attention', count(DISTINCT shipment_id) FILTER (WHERE attention),
    'verified_updates', (SELECT count(*) FROM writes WHERE status IN ('verified', 'observed_match')
        AND conversation_id IN (SELECT conversation_id FROM scope)),
    'median_minutes', (percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM changed_at - contacted_at) / 60)
        FILTER (WHERE verified AND changed_at >= contacted_at))::float8
) FROM scope)"""


def _groups(column):
    return f"""(SELECT coalesce(json_agg(g ORDER BY g.events DESC, g.name), '[]') FROM (
        SELECT {column} AS name, count(*) AS events, count(DISTINCT shipment_id) AS shipments,
            count(DISTINCT shipment_id) FILTER (WHERE contacted) AS contacted,
            count(DISTINCT shipment_id) FILTER (WHERE simulated
                AND shipment_id NOT IN (SELECT shipment_id FROM scope WHERE contacted)) AS simulated,
            count(DISTINCT shipment_id) FILTER (WHERE verified AND action <> 'rto') AS rescued,
            count(DISTINCT shipment_id) FILTER (WHERE attention) AS attention
        FROM scope GROUP BY 1) g)"""


REPORT = text(SCOPE + f"""
SELECT json_build_object(
    'totals', {TOTALS}, 'reasons', {_groups('reason')}, 'brands', {_groups('brand')},
    'languages', {_groups("coalesce(language, 'unknown')")},
    'outcomes', (SELECT coalesce(json_object_agg(kind, n), '{{}}') FROM (
        SELECT CASE WHEN conversation_id IS NULL THEN 'not_contacted' WHEN verified THEN action
            WHEN state = 'OPTED_OUT' THEN 'opted_out' WHEN uncertain THEN 'pending_verification'
            WHEN attention THEN 'human_review'
            WHEN simulated THEN 'simulated_only' ELSE 'in_progress' END AS kind, count(*) AS n
        FROM scope GROUP BY 1) k),
    'days', (SELECT coalesce(json_agg(d ORDER BY d.day), '[]') FROM (
        SELECT day, count(*) AS events, count(DISTINCT shipment_id) FILTER (WHERE contacted) AS contacted,
            count(DISTINCT shipment_id) FILTER (WHERE verified) AS verified FROM scope GROUP BY 1) d),
    'calls', (SELECT json_build_object('count', count(*), 'cost_paise', coalesce(sum(settled_paise), 0)) FROM voice_calls
        WHERE tenant_id = :tenant AND mode = 'live' AND dispatched_at IS NOT NULL
          AND conversation_id IN (SELECT conversation_id FROM scope)),
    'now', json_build_object(
        'awaiting_reply', (SELECT count(*) FROM conversations WHERE tenant_id = :tenant AND owner = 'AI'
            AND state IN ('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION')
            AND id NOT IN (SELECT conversation_id FROM reach WHERE simulated)
            AND id NOT IN (SELECT conversation_id FROM played)),
        'simulated', (SELECT count(*) FROM conversations WHERE tenant_id = :tenant AND owner = 'AI'
            AND state IN ('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION')
            AND id IN (SELECT conversation_id FROM reach WHERE simulated)
            AND id NOT IN (SELECT conversation_id FROM played)),
        'review', (SELECT count(*) FROM conversations c WHERE c.tenant_id = :tenant
            AND c.id NOT IN (SELECT conversation_id FROM played) AND (c.state IN ('NEEDS_REVIEW', 'HUMAN_OWNED')
            OR (c.state IN ('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION') AND c.id IN (SELECT conversation_id FROM asked)))),
        'uncertain', (SELECT count(*) FROM writes WHERE status = 'uncertain'
            AND conversation_id NOT IN (SELECT conversation_id FROM played)),
        'overdue', (SELECT count(*) FROM jobs WHERE tenant_id = :tenant AND kind = 'recovery_reminder'
            AND status = 'pending' AND due_at < now() - interval '15 minutes'
            AND payload->>'conversation_id' NOT IN (SELECT conversation_id FROM played)),
        'not_contacted', (SELECT count(*) FROM ndr_events e WHERE e.tenant_id = :tenant
            AND NOT EXISTS (SELECT 1 FROM conversations c WHERE c.ndr_event_id = e.id))),
    'synced_at', (SELECT last_batch_success FROM tms_health WHERE tenant_id = :tenant),
    'first_event', (SELECT min(occurred_at) FROM ndr_events WHERE tenant_id = :tenant)
) AS report""")
PREVIOUS = text(SCOPE + f'\nSELECT {TOTALS} AS report')


def bounds(from_date, to_date):
    """Inclusive Indian calendar days."""
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, 'Invalid date range')
    start = datetime.combine(from_date, time.min, INDIA_TIME) if from_date else datetime(2000, 1, 1, tzinfo=timezone.utc)
    last = min(to_date or date(2100, 1, 1), date(2100, 1, 1))
    return start, datetime.combine(last + timedelta(days=1), time.min, INDIA_TIME)


def share(part, whole):
    return round(100 * part / whole, 1) if whole else None


@router.get('/analytics')
def analytics(tenant_id: str, from_date: date | None = None, to_date: date | None = None,
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    start, end = bounds(from_date, to_date)
    report = db.scalar(REPORT, {'tenant': tenant_id, 'start': start, 'end': end})
    totals, calls = report['totals'], report.pop('calls')
    totals['rescue_rate'] = share(totals['rescued'], totals['contacted'])
    # Unknown stays unknown. Without a genuine call there is no measured cost.
    totals['cost_per_rescue_paise'] = (round(calls['cost_paise'] / totals['rescued'])
                                       if calls['count'] and totals['rescued'] else None)
    report['potential_savings_rupees'] = ([cost * totals['rescued'] for cost in RTO_COST_RUPEES]
                                          if totals['rescued'] else None)
    report['previous'] = None
    if from_date and to_date and report['first_event'] and datetime.fromisoformat(report['first_event']) < start:
        length = end - start
        before = db.scalar(PREVIOUS, {'tenant': tenant_id, 'start': start - length, 'end': start})
        # Compare only with a period the data fully covers.
        if before['events'] and datetime.fromisoformat(report['first_event']) <= start - length + timedelta(days=1):
            before['rescue_rate'] = share(before['rescued'], before['contacted'])
            report['previous'] = before
    report['generated_at'] = datetime.now(timezone.utc)
    return report


@router.get('/activity')
def activity(tenant_id: str, limit: int = Query(12, ge=1, le=50),
             user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    simulated = is_demo(db, tenant_id)
    # The first message is stored only as a message, so it is read from there, as the shipment journey does.
    rows = db.execute(text("""WITH opened AS (
            SELECT DISTINCT ON (conversation_id) conversation_id, id, channel, created_at FROM messages
            WHERE tenant_id = :tenant AND actor = 'agent' ORDER BY conversation_id, created_at, id
        ), recent AS (
            (SELECT t.id, t.event_type, t.metadata_json->>'status' AS status, t.metadata_json->>'owner' AS owner, t.created_at,
                t.shipment_id, CAST(NULL AS varchar) AS event_id, CAST(NULL AS varchar) AS channel
             FROM timeline_events t JOIN shipments p ON p.id = t.shipment_id AND p.tenant_id = t.tenant_id
             WHERE t.tenant_id = :tenant AND NOT """ + NOT_OPERATIONAL.format(shipment='p') + """ ORDER BY t.created_at DESC, t.id DESC LIMIT :limit)
            UNION ALL
            (SELECT o.id, 'outreach_started', NULL, NULL, o.created_at, e.shipment_id, e.id, o.channel
             FROM opened o JOIN conversations c ON c.id = o.conversation_id AND c.tenant_id = :tenant
             JOIN ndr_events e ON e.id = c.ndr_event_id AND e.tenant_id = :tenant
             JOIN shipments p ON p.id = e.shipment_id AND p.tenant_id = :tenant
             WHERE NOT """ + NOT_OPERATIONAL.format(shipment='p') + """ ORDER BY o.created_at DESC, o.id DESC LIMIT :limit)
        ) SELECT r.event_type, r.status, r.owner, r.channel, r.created_at, s.awb,
            coalesce(r.event_id, (SELECT e.id FROM ndr_events e WHERE e.shipment_id = s.id AND e.tenant_id = :tenant
                ORDER BY e.occurred_at DESC LIMIT 1)) AS event_id
        FROM recent r JOIN shipments s ON s.id = r.shipment_id AND s.tenant_id = :tenant
        ORDER BY r.created_at DESC, r.id DESC LIMIT :limit"""),
        {'tenant': tenant_id, 'limit': limit}).mappings()
    return [{'type': row['event_type'], 'status': row['status'], 'owner': row['owner'], 'at': row['created_at'],
             'awb': row['awb'], 'event_id': row['event_id'], 'source': row['channel'],
             'simulated': simulated or row['channel'] == 'simulator' or row['event_type'].startswith('simulated')}
            for row in rows]


@router.get('/inbox')
def inbox(tenant_id: str, q: str = Query('', max_length=100), view: str = Query('', pattern='^(attention|open|closed|telegram)?$'),
          offset: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=60),
          user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    escaped = q.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    rows = db.execute(text("""SELECT * FROM (SELECT e.id AS event_id, e.reason, s.awb, b.name AS brand, c.id AS conversation_id,
            c.state, c.owner, c.language, """ + SIMULATED_ONLY.format(conversation='c.id') + """ AS simulated,
            CASE WHEN """ + TELEGRAM_TEST.format(shipment='s') + """ THEN 'telegram' WHEN """ + WEB_TEST.format(shipment='s') + """ THEN 'web_test' ELSE 'chat' END AS channel, m.actor AS last_actor, m.protected_text AS last_text,
            coalesce(m.created_at, e.occurred_at) AS last_at,
            (c.state IN ('NEEDS_REVIEW', 'HUMAN_OWNED') OR (c.state IN ('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION')
                AND EXISTS (SELECT 1 FROM outcomes o WHERE o.conversation_id = c.id AND o.resolution = 'human_request'))) AS attention,
            EXISTS (SELECT 1 FROM proposals p LEFT JOIN tms_reattempts r ON r.operation_id::text = p.id AND r.tenant_id = p.tenant_id
                LEFT JOIN tms_operations o ON o.proposal_id = p.id AND o.tenant_id = p.tenant_id
                WHERE p.conversation_id = c.id AND p.tenant_id = :tenant AND 'uncertain' IN (r.status, o.status)) AS uncertain
        FROM conversations c JOIN ndr_events e ON e.id = c.ndr_event_id AND e.tenant_id = :tenant
        JOIN shipments s ON s.id = e.shipment_id AND s.tenant_id = :tenant
        LEFT JOIN brands b ON b.id = s.brand_id AND b.tenant_id = :tenant
        LEFT JOIN LATERAL (SELECT actor, protected_text, created_at FROM messages
            WHERE conversation_id = c.id AND tenant_id = :tenant ORDER BY created_at DESC, id DESC LIMIT 1) m ON true
        WHERE c.tenant_id = :tenant AND NOT """ + PLAYED.format(shipment='s') + """ AND (:q = '' OR s.awb ILIKE '%' || :q || '%' OR b.name ILIKE '%' || :q || '%')) rows
        WHERE :view = '' OR (:view = 'telegram' AND channel = 'telegram') OR (:view = 'attention' AND attention)
            OR (:view = 'open' AND state IN ('CONTACTED', 'COLLECTING', 'AWAITING_CONFIRMATION', 'HUMAN_OWNED', 'NEEDS_REVIEW'))
            OR (:view = 'closed' AND state IN ('RESOLVED', 'OPTED_OUT', 'CLOSED_REFUSED'))
        ORDER BY last_at DESC, event_id LIMIT :limit OFFSET :offset"""),
        {'tenant': tenant_id, 'q': escaped, 'view': view, 'limit': limit + 1, 'offset': offset}).mappings().all()
    return {'items': [dict(row) for row in rows[:limit]], 'has_more': len(rows) > limit}


def link_view(db, tenant_id, conversation_id):
    link = conversation_id and db.scalar(select(TelegramLink).where(
        TelegramLink.tenant_id == tenant_id, TelegramLink.conversation_id == conversation_id))
    if not link:
        return None
    return {'status': 'closed' if link.closed_at else 'connected' if link.used_at
            else 'expired' if link.expires_at <= datetime.now(timezone.utc) else 'waiting',
            'tester': link.recipient_label, 'connected_at': link.used_at, 'expires_at': link.expires_at}


def masked(value, keep):
    return value[:keep] + '•••' if value else None


def offer_details(proposal):
    """What is being changed, without the full address."""
    payload = proposal.payload or {}
    if proposal.action == 'reattempt':
        return {'date': payload.get('date'), 'slot': payload.get('slot')}
    if proposal.action == 'address':
        desired = payload.get('desired') or {}
        return {'street': masked(desired.get('line1'), 4), 'city': desired.get('city'),
                'pincode': masked(desired.get('pincode'), 3)}
    return {}


SOURCES = {'customer_turn': ('customer', 'chat'), 'opt_out': ('customer', 'chat'), 'human_requested': ('customer', 'chat'),
           'ownership_changed': ('operator', 'console'), 'operator_message': ('operator', 'console'),
           'tms_operation': ('system', 'courier'), 'courier_opt_out': ('system', 'courier'),
           'simulated_reminder': ('ai', 'simulator'), 'telegram_connected': ('customer', 'telegram'), WEB_TEST_EVENT: ('operator', 'console'),
           'telegram_delivery': ('system', 'telegram')}


def journey(db, tenant_id, record):
    """Merge every stored fact about the shipment into one ordered list. Nothing here is inferred progress."""
    events = [{'type': 'ndr_received', 'at': row.occurred_at, 'actor': 'courier', 'source': 'courier',
               'data': {'reason': row.reason, 'attempt': row.attempt}}
              for row in db.scalars(select(NDREvent).where(NDREvent.tenant_id == tenant_id,
                                                           NDREvent.shipment_id == record['shipment_id']))]
    events += [{'type': row.event_type, 'at': row.created_at,
                'actor': SOURCES.get(row.event_type, ('system', 'system'))[0],
                'source': SOURCES.get(row.event_type, ('system', 'system'))[1],
                'data': {key: value for key, value in row.metadata_json.items()
                         if key in {'operation_id', 'status', 'owner', 'previous_state', 'reason'}}}
               for row in db.scalars(select(TimelineEvent).where(
                   TimelineEvent.tenant_id == tenant_id, TimelineEvent.shipment_id == record['shipment_id'])
                   .order_by(TimelineEvent.created_at.desc(), TimelineEvent.id.desc()).limit(100))]
    if record['conversation_id']:
        first = db.execute(select(Message.created_at, Message.channel).where(
            Message.tenant_id == tenant_id, Message.conversation_id == record['conversation_id'], Message.actor == 'agent')
            .order_by(Message.created_at, Message.id).limit(1)).one_or_none()
        if first:
            events.append({'type': 'outreach_started', 'at': first.created_at, 'actor': 'ai', 'source': first.channel, 'data': {}})
        for row in db.scalars(select(Proposal).where(
                Proposal.tenant_id == tenant_id, Proposal.conversation_id == record['conversation_id'],
                Proposal.created_at.is_not(None))):
            events.append({'type': 'proposal_created', 'at': row.created_at, 'actor': 'ai', 'source': 'policy',
                           'data': {'action': row.action, 'status': row.confirmation_status, 'operation_id': row.id,
                                    **offer_details(row)}})
    order = ('ndr_received', 'outreach_started', 'customer_turn', 'human_requested', 'opt_out', 'proposal_created')
    return sorted(events, key=lambda item: (item['at'], order.index(item['type']) if item['type'] in order else len(order)))


def stages(record, events, operation):
    """Current state of each step. "verified" is set only from the courier's own record."""
    kinds = {event['type'] for event in events}
    proposal = record['proposal']
    confirmation = proposal['confirmation'] if proposal else None
    closed = record['opted_out']
    offered = confirmation in {'pending', 'confirmed'}
    review = any(event['data'].get('status') == 'requires_human_review' for event in events)
    courier = ('verified' if operation in {'verified', 'observed_match'} else 'failed' if operation == 'rejected'
               else 'review' if operation == 'uncertain' and review else 'uncertain' if operation == 'uncertain' else 'waiting')
    return [
        {'key': 'failed', 'status': 'done'},
        {'key': 'contacted', 'status': 'done' if 'outreach_started' in kinds else 'waiting'},
        {'key': 'resolution', 'status': 'done' if offered else 'stopped' if closed else 'waiting'},
        {'key': 'confirmed', 'status': 'done' if confirmation == 'confirmed' else 'stopped' if closed
            else 'current' if confirmation == 'pending' else 'waiting'},
        {'key': 'courier', 'status': 'stopped' if closed and courier == 'waiting' else courier},
    ]


def checks(db, tenant_id, record, operation):
    """The conditions the write path enforces, evaluated from stored state."""
    policy = shipment_policy(db, tenant_id, record['shipment_id'])
    proposal = record['proposal']
    return [
        {'key': 'contact_allowed', 'passed': not record['opted_out']},
        {'key': 'automation_in_control', 'passed': record['owner'] != 'HUMAN'},
        {'key': 'action_allowed', 'passed': proposal['action'] in policy.actions if proposal else None},
        {'key': 'explicit_yes', 'passed': proposal['confirmation'] == 'confirmed' if proposal else None},
        {'key': 'courier_record_matches', 'passed': None if operation in {None, 'uncertain'} else operation != 'rejected'},
    ]


def case(db, tenant_id, event_id, message_offset=0):
    record = detail(db, tenant_id, event_id, message_offset)
    proposal = record['proposal']
    if proposal:
        row = db.get(Proposal, proposal['id'])
        proposal.update(details=offer_details(row), created_at=row.created_at)
    operation = proposal['operation'] if proposal else None
    record['timeline'] = journey(db, tenant_id, record)
    record['stages'] = stages(record, record['timeline'], operation)
    record['checks'] = checks(db, tenant_id, record, operation)
    record['human_requested'] = any(event['type'] == 'human_requested' for event in record['timeline'])
    record['uncertain'] = db.scalar(text("""SELECT EXISTS (SELECT 1 FROM proposals p
        LEFT JOIN tms_reattempts r ON r.operation_id::text = p.id AND r.tenant_id = p.tenant_id
        LEFT JOIN tms_operations o ON o.proposal_id = p.id AND o.tenant_id = p.tenant_id
        WHERE p.tenant_id = :tenant AND p.conversation_id = :conversation AND 'uncertain' IN (r.status, o.status))"""),
        {'tenant': tenant_id, 'conversation': record['conversation_id']})
    record['telegram'] = link_view(db, tenant_id, record['conversation_id'])
    if record['telegram']:
        for event in record['timeline']:
            if event['source'] == 'chat':
                event['source'] = 'telegram'
    record['web_test'] = is_web_test(db, tenant_id, record['shipment_id'])
    record['courier'] = courier_kind(db, tenant_id)
    record['simulated_courier'], record['played'] = None, False
    if is_demo(db, tenant_id):
        record['played'] = record['awb'].startswith(PLAYED_PREFIX)
        for event in record['timeline']:
            if record['played'] and event['actor'] == 'customer':
                event['source'] = 'simulator'
        courier = db.get(DemoCourierShipment, (tenant_id, record['awb']), populate_existing=True)
        if courier:
            record['simulated_courier'] = {
                'changes_received': courier.writes, 'answering': courier.fault != 'reads_down',
                'next_attempt': courier.state['next_attempt'], 'payment_mode': courier.state['payment_mode'],
                'status': courier.state['status'], 'opted_out': courier.state['opted_out']}
    return record


@router.get('/cases/{event_id}')
def read_case(tenant_id: str, event_id: str, message_offset: int = Query(0, ge=0),
              user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    return case(db, tenant_id, event_id, message_offset)


@router.get('/brands')
def brands(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, CONSOLE)
    counts = dict(db.execute(text('SELECT brand_id, count(*) FROM shipments s WHERE tenant_id = :tenant AND NOT '
                                  + NOT_OPERATIONAL.format(shipment='s') + ' GROUP BY 1'),
                             {'tenant': tenant_id}).all())
    return [{'id': brand.id, 'name': brand.name, 'shipments': counts.get(brand.id, 0),
             'policy': BrandPolicy.model_validate(brand.policy).model_dump(mode='json')}
            for brand in db.scalars(select(Brand).where(Brand.tenant_id == tenant_id).order_by(Brand.name).limit(200))]
