"""Guest workspaces: isolation, limits, the simulated courier and read models."""
import asyncio
import os
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app import demo, evaluator, insights, main
from app.config import settings
from app.db import SessionLocal, engine
from app.demo_courier import DemoKey
from app.models import (Conversation, DemoWorkspace, Membership, Message, NDREvent, Proposal, Shipment, Tenant,
                        TMSOperation, User, VoiceCall)
from app.recovery_copy import OUTCOMES
from app.security import issue_token, passwords
from app.system_status import courier_state

pytestmark = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                                reason='requires explicitly enabled isolated PostgreSQL')
THROTTLES = (demo.new_guests, demo.all_guests, demo.guest_turns, demo.resets)


@pytest.fixture
def client():
    for throttle in THROTTLES:
        throttle.clear()
    with TestClient(main.app) as value:
        yield value
    for throttle in THROTTLES:
        throttle.clear()


class Guest:
    def __init__(self, client, **body):
        response = client.post('/api/v1/demo/session', json=body)
        assert response.status_code == 201, response.text
        self.client, self.headers = client, {'Authorization': 'Bearer ' + response.json()['access_token']}
        self.me = self.get('/api/v1/auth/me').json()
        self.tenant = self.me['memberships'][0]['tenant_id']
        self.base = f'/api/v1/tenants/{self.tenant}'

    def get(self, path):
        return self.client.get(path, headers=self.headers)

    def post(self, path, body=None):
        return self.client.post(path, json=body, headers=self.headers)

    def start(self, scenario='unreachable', language='en'):
        response = self.post('/api/v1/demo/scenarios', {'scenario': scenario, 'language': language})
        assert response.status_code == 201, response.text
        return response.json()

    def say(self, conversation, words):
        return self.post(f'/api/v1/demo/conversations/{conversation}/messages', {'text': words})


@pytest.fixture
def owner(client):
    """A private workspace with one shipment, one conversation and an admin."""
    with SessionLocal.begin() as db:
        tenant = Tenant(name='private')
        user = User(email=f'{uuid4()}@example.invalid', password_hash=passwords.hash('owner-password'))
        db.add_all([tenant, user])
        db.flush()
        db.add(Membership(tenant_id=tenant.id, user_id=user.id, role='admin'))
        shipment = Shipment(tenant_id=tenant.id, awb='PRIVATE-1')
        db.add(shipment)
        db.flush()
        event = NDREvent(tenant_id=tenant.id, shipment_id=shipment.id, external_event_id='private-1', reason='ADDRESS_ISSUE')
        db.add(event)
        db.flush()
        conversation = Conversation(tenant_id=tenant.id, ndr_event_id=event.id, state='CONTACTED')
        db.add(conversation)
        db.flush()
        return {'tenant': tenant.id, 'email': user.email, 'user': user.id, 'shipment': shipment.id, 'event': event.id,
                'conversation': conversation.id, 'headers': {'Authorization': 'Bearer ' + issue_token(user.id)}}


def test_any_email_starts_a_guest_and_never_becomes_an_identity(client, owner):
    guest = Guest(client, name='  Asha\u0000 ', email=owner['email'])
    assert guest.me['email'] is None and guest.me['guest']['name'] == 'Asha'
    assert [m['role'] for m in guest.me['memberships']] == ['guest'] and guest.tenant != owner['tenant']
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.email == owner['email'])) == 1
        user = db.get(User, guest.me['id'])
        assert user.email.endswith('@guest.invalid')
    assert client.post('/api/v1/auth/login', json={'email': user.email, 'password': 'guest-no-password'}).status_code == 401
    assert client.post('/api/v1/demo/session', json={'email': 'not an email'}).status_code == 422
    # The owner still signs in with a password and still sees only the private workspace.
    signed = client.post('/api/v1/auth/login', json={'email': owner['email'], 'password': 'owner-password'})
    assert signed.status_code == 200
    me = client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer ' + signed.json()['access_token']}).json()
    assert me['guest'] is None and me['memberships'] == [{'tenant_id': owner['tenant'], 'role': 'admin'}]


def test_guest_cannot_reach_any_tenant_route_of_another_workspace(client, owner):
    """Walk every registered tenant route, so a new route cannot be missed."""
    guest, other = Guest(client), Guest(client)
    values = {'tenant_id': None, 'event_id': owner['event'], 'conversation_id': owner['conversation'],
              'shipment_id': owner['shipment'], 'proposal_id': str(uuid4()), 'call_id': str(uuid4()),
              'brand_id': str(uuid4()), 'action': 'takeover'}
    bodies = {'reattempt': {'date': '2026-12-28', 'slot': 'morning'}, 'messages': {'text': 'x'}, 'policy': {},
              'control': {'paused': False}, 'review': {'action': 'recheck'},
              'events': {'event_id': str(uuid4()), 'kind': 'ringing'},
              'calls': {'conversation_id': owner['conversation'], 'recipient': 'owner'}}
    checked = 0
    for path, operations in main.app.openapi()['paths'].items():
        if '{tenant_id}' not in path:
            continue
        for method in operations:
            for tenant in (owner['tenant'], other.tenant):
                url = path.format(**{**values, 'tenant_id': tenant})
                body = bodies.get(path.rsplit('/', 1)[-1])
                response = client.request(method, url, headers=guest.headers, json=body if method == 'post' else None)
                # The voice simulator is off by default and answers 404 before it looks at anything.
                assert response.status_code in ((404, 422) if 'voice-simulator' in path else (403,)), (method, url, response.text)
                checked += 1
    assert checked >= 40


def test_guest_role_is_refused_by_owner_only_routes_in_its_own_workspace(client):
    guest = Guest(client)
    record = guest.start()
    call = {'conversation_id': record['conversation_id'], 'recipient': 'owner'}
    for path, body in (('/voice/calls', call), ('/voice/control', {'paused': False}),
                       (f'/voice/calls/{uuid4()}/review', {'action': 'recheck'}), (f'/tms/reattempts/{uuid4()}', None),
                       (f'/recovery/{record["event_id"]}/reattempt', {'date': '2026-12-28', 'slot': 'morning'})):
        assert guest.post(guest.base + path, body).status_code == 403, path
    for path in ('/voice/status', '/voice/calls', '/integrations/tms', f'/voice/eligibility/{record["conversation_id"]}'):
        assert guest.get(guest.base + path).status_code == 403, path


def test_demo_routes_refuse_owners_other_guests_and_strangers(client, owner):
    first, second = Guest(client), Guest(client)
    record = first.start()
    assert second.say(record['conversation_id'], 'yes').status_code == 404
    assert second.post(f'/api/v1/demo/conversations/{record["conversation_id"]}/check-courier').status_code == 404
    assert first.say(owner['conversation'], 'STOP').status_code == 404
    for path in ('/api/v1/demo/reset', '/api/v1/demo/voice/calls'):
        assert client.post(path, json={}, headers=owner['headers']).status_code == 403
        assert client.post(path, json={}).status_code in {401, 403}
    with SessionLocal() as db:
        assert db.get(Conversation, owner['conversation']).state == 'CONTACTED'


def test_expired_sessions_stop_working_and_only_their_data_is_removed(client, owner):
    old, current = Guest(client), Guest(client)
    record = old.start()
    old.say(record['conversation_id'], 'STOP')
    call = old.post('/api/v1/demo/voice/calls', {'language': 'en'}).json()
    old.post(f'/api/v1/demo/voice/calls/{call["id"]}/events', {'event_id': str(uuid4()), 'kind': 'ringing'})
    with SessionLocal.begin() as db:
        db.get(DemoWorkspace, old.tenant).expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    assert old.post('/api/v1/demo/scenarios', {'scenario': 'stop'}).status_code == 401
    expired = issue_token(old.me['id'], datetime.now(timezone.utc) - timedelta(seconds=1))
    assert client.get('/api/v1/auth/me', headers={'Authorization': 'Bearer ' + expired}).status_code == 401
    demo.purge_expired()
    assert old.get('/api/v1/auth/me').status_code == 401
    with SessionLocal() as db:
        assert db.get(Tenant, old.tenant) is None and db.get(Tenant, current.tenant) and db.get(Tenant, owner['tenant'])
        for table in ('shipments', 'messages', 'proposals', 'jobs', 'opt_outs', 'demo_courier', 'voice_calls', 'brands'):
            assert db.scalar(text(f'SELECT count(*) FROM {table} WHERE tenant_id = :t'), {'t': old.tenant}) == 0
    assert current.get(current.base + '/operations/queue').json()['total'] > 40


def test_reset_restores_only_the_callers_workspace(client, owner):
    first, second = Guest(client), Guest(client)
    mine, theirs = first.start(), second.start()
    before = second.get(second.base + '/operations/queue').json()['total']
    assert first.post('/api/v1/demo/reset').status_code == 200
    assert first.get(f'{first.base}/operations/cases/{mine["event_id"]}').status_code == 404
    assert first.get(first.base + '/operations/queue').json()['total'] > 40
    assert second.get(f'{second.base}/operations/cases/{theirs["event_id"]}').status_code == 200
    assert second.get(second.base + '/operations/queue').json()['total'] == before
    with SessionLocal() as db:
        assert db.get(Shipment, owner['shipment'])


def test_guest_creation_and_turns_are_limited(client, monkeypatch):
    statuses = [client.post('/api/v1/demo/session', json={}, headers={'X-Forwarded-For': '203.0.113.9'}).status_code
                for _ in range(demo.new_guests.limit + 1)]
    assert statuses == [201] * demo.new_guests.limit + [429]
    guest = Guest(client)
    record = guest.start()
    monkeypatch.setattr(demo.guest_turns, 'limit', 3)
    assert [guest.say(record['conversation_id'], 'hello').status_code for _ in range(3)] == [200, 200, 429]
    monkeypatch.setattr(demo.guest_turns, 'limit', 100)
    monkeypatch.setattr(demo, 'MAX_SCENARIOS', 1)
    assert guest.post('/api/v1/demo/scenarios', {'scenario': 'stop'}).status_code == 429


def test_a_full_demo_makes_room_from_unused_workspaces_only(client, monkeypatch):
    with SessionLocal() as db:
        demo.purge(db, DemoWorkspace.created_at.is_not(None), limit=1000)
    used, unused = Guest(client), Guest(client)
    used.start()
    monkeypatch.setattr(demo, 'MAX_WORKSPACES', 2)
    assert client.post('/api/v1/demo/session', json={}).status_code == 503
    with SessionLocal.begin() as db:
        db.execute(text("UPDATE demo_workspaces SET created_at = now() - interval '1 hour'"))
    assert client.post('/api/v1/demo/session', json={}).status_code == 201
    assert used.get('/api/v1/auth/me').status_code == 200 and unused.get('/api/v1/auth/me').status_code == 401


def test_demo_can_be_turned_off(client, monkeypatch):
    monkeypatch.setattr(settings(), 'enable_guest_demo', False)
    assert client.post('/api/v1/demo/session', json={}).status_code == 404


RESULTS = {'unreachable': 'reattempt', 'wrong_address': 'address', 'reschedule': 'reattempt', 'cod_not_ready': 'reattempt',
           'refused': 'rto', 'not_ordered': 'rto', 'prepaid': 'payment-mode'}


@pytest.mark.parametrize('saturday', [False, True])
@pytest.mark.parametrize('language', ['en', 'hi', 'hinglish', 'ta'])
def test_every_scenario_works_with_its_suggested_replies(client, language, saturday, monkeypatch):
    """On a Saturday, "tomorrow" is a Sunday without deliveries, so the suggestions change."""
    real = datetime.now(demo.INDIA_TIME)
    fixed = real + timedelta(days=(5 - real.weekday()) % 7 + (0 if saturday else 2))

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed.astimezone(tz) if tz == demo.INDIA_TIME else datetime.now(tz)

    from app import recovery, tms_writes
    for module in (demo, recovery, evaluator):
        monkeypatch.setattr(module, 'datetime', Clock)
    if fixed.date() != real.date():
        # The write ledger reads the real clock, so move it too.
        monkeypatch.setattr(tms_writes, 'datetime', type('Fixed', (datetime,), {'now': classmethod(lambda cls, tz=None: fixed.astimezone(tz))}))
    guest = Guest(client)
    for scenario in demo.SCENARIOS:
        demo.guest_turns.clear()
        record = guest.start(scenario, language)
        for words in record['suggestions']:
            answer = guest.say(record['conversation_id'], words)
            assert answer.status_code == 200, answer.text
            if words != record['suggestions'][-1]:
                # An offer alone changes nothing at the courier.
                waiting = answer.json()['case']
                assert waiting['proposal']['confirmation'] == 'pending' and not answer.json()['verified'], (scenario, words)
                assert waiting['simulated_courier']['changes_received'] == 0
        case = answer.json()['case']
        courier = case['stages'][-1]['status']
        if scenario in RESULTS:
            assert (case['state'], case['proposal']['action'], courier) == ('RESOLVED', RESULTS[scenario], 'verified'), scenario
            assert case['simulated_courier']['changes_received'] == 1
        elif scenario == 'stop':
            assert case['state'] == 'OPTED_OUT' and case['simulated_courier']['opted_out']
        elif scenario == 'human':
            assert case['human_requested'] and case['state'] == 'CONTACTED'
        else:
            assert courier == 'uncertain' and case['simulated_courier']['answering'] is False


def test_lost_response_is_settled_by_reading_and_sent_once(client):
    guest = Guest(client)
    record = guest.start('lost_response')
    for words in record['suggestions']:
        answer = guest.say(record['conversation_id'], words).json()
    assert not answer['verified'] and answer['case']['stages'][-1]['status'] == 'uncertain'
    checked = guest.post(f'/api/v1/demo/conversations/{record["conversation_id"]}/check-courier').json()
    assert checked['settled'] and checked['case']['proposal']['operation'] == 'observed_match'
    assert checked['case']['state'] == 'RESOLVED' and checked['case']['stages'][-1]['status'] == 'verified'
    assert checked['case']['simulated_courier']['changes_received'] == 1
    assert guest.post(f'/api/v1/demo/conversations/{record["conversation_id"]}/check-courier').status_code == 409


def test_guest_takeover_pauses_automation_until_release(client):
    guest = Guest(client)
    record = guest.start('human')
    guest.say(record['conversation_id'], record['suggestions'][0])
    inbox = guest.get(guest.base + '/operations/inbox?view=attention').json()['items']
    assert record['conversation_id'] in {item['conversation_id'] for item in inbox}
    ownership = f'{guest.base}/conversations/{record["conversation_id"]}/ownership/'
    assert guest.post(ownership + 'takeover', {'reason': 'customer_request'}).json()['owner'] == 'HUMAN'
    answer = guest.say(record['conversation_id'], 'Please deliver tomorrow evening.').json()
    assert answer['case']['proposal'] is None and answer['case']['simulated_courier']['changes_received'] == 0
    sent = guest.post(f'{guest.base}/operations/conversations/{record["conversation_id"]}/messages', {'text': 'Hello'})
    assert sent.status_code == 201
    assert guest.post(ownership + 'release').json() == {'owner': 'AI', 'state': 'COLLECTING'}


def test_simulated_call_never_creates_a_provider_call_or_courier_change(client, monkeypatch):
    from app.sarvam import SarvamVoice
    monkeypatch.setattr(SarvamVoice, '__init__', lambda *_, **__: pytest.fail('a guest reached the voice provider'))
    guest = Guest(client)
    call = guest.post('/api/v1/demo/voice/calls', {'language': 'en'}).json()

    def event(kind, **extra):
        return guest.post(f'/api/v1/demo/voice/calls/{call["id"]}/events', {'event_id': str(uuid4()), 'kind': kind, **extra})

    assert event('final', transcript='yes').status_code == 409  # Consent comes first.
    for kind in ('ringing', 'answered', 'consent'):
        assert event(kind).status_code == 200
    offer = event('final', transcript=call['suggestions'][0]).json()
    assert offer['offer_presented'] and offer['reply']
    assert event('final', transcript='yes').json()['reply'] == 'Confirmation recorded for the simulation.'
    done = event('completed').json()
    assert done['status'] == 'completed' and done['messages'][-2]['text'] == 'yes'
    with SessionLocal() as db:
        row = db.get(VoiceCall, call['id'])
        assert (row.mode, row.provider, row.provider_call_id, row.reserved_paise) == ('simulator', None, None, 0)
        assert db.scalar(text('SELECT writes FROM demo_courier WHERE tenant_id=:t AND awb=:a'),
                         {'t': guest.tenant, 'a': call['awb']}) == 0
    other = Guest(client)
    assert other.post(f'/api/v1/demo/voice/calls/{call["id"]}/events',
                      {'event_id': str(uuid4()), 'kind': 'ringing'}).status_code == 404


def test_guest_turns_never_ask_the_owners_model(client, monkeypatch):
    config = settings()
    monkeypatch.setattr(config, 'enable_nvidia_clarification', True)
    monkeypatch.setattr(evaluator, 'suggest_clarification', lambda *_: pytest.fail('a guest used the model'))
    guest = Guest(client)
    record = guest.start('wrong_address')
    answer = guest.say(record['conversation_id'], 'Change my address and I want to pay online')
    assert answer.status_code == 200 and answer.json()['understood']['also']


def test_supplied_text_cannot_select_the_simulated_courier():
    assert not isinstance('simulated-courier', DemoKey)
    gateway = evaluator.gateway_for('simulated-courier')
    assert type(gateway.client._transport).__name__ != 'DemoTransport'
    asyncio.run(gateway.client.aclose())


def test_brand_policy_changes_stay_in_the_guest_workspace(client):
    first, second = Guest(client), Guest(client)
    brand = first.get(first.base + '/operations/brands').json()[0]
    changed = {**brand['policy'], 'tone': 'concise'}
    assert second.post(f'{second.base}/brands/{brand["id"]}/policy', changed).status_code == 404
    assert first.post(f'{first.base}/brands/{brand["id"]}/policy', changed).json()['tone'] == 'concise'
    assert {b['policy']['tone'] for b in second.get(second.base + '/operations/brands').json()} == {'professional'}


# Read models

@pytest.mark.parametrize('language', ['en', 'hi', 'hinglish', 'ta'])
def test_a_change_the_brand_turned_off_is_refused_with_an_answer(client, language):
    guest = Guest(client)
    for brand in guest.get(guest.base + '/operations/brands').json():
        policy = brand['policy'] | {'actions': [item for item in brand['policy']['actions'] if item != 'address']}
        assert guest.post(f"{guest.base}/brands/{brand['id']}/policy", policy).status_code == 200
    record = guest.start('wrong_address', language)
    answer = guest.say(record['conversation_id'], record['suggestions'][0]).json()
    last = answer['case']['messages'][-1]
    assert answer['reply'] == OUTCOMES['not_offered'][language]
    assert (last['actor'], last['text']) == ('agent', answer['reply'])
    assert answer['case']['proposal'] is None and answer['case']['simulated_courier']['changes_received'] == 0


def test_analytics_counts_match_known_rows_and_keep_unknown_apart_from_zero(client, owner):
    base = f'/api/v1/tenants/{owner["tenant"]}/operations'
    start = datetime(2026, 11, 10, 6, tzinfo=timezone.utc)
    with SessionLocal.begin() as db:
        # The fixture's event moves out of the range used below.
        db.get(NDREvent, owner['event']).occurred_at = start - timedelta(days=40)

        def add(awb, *, same=None, action=None, status='verified', state='CONTACTED', day=0, replied=True, contacted=True,
                channel='chat'):
            shipment = same or Shipment(tenant_id=owner['tenant'], awb=awb)
            db.add(shipment)
            db.flush()
            event = NDREvent(tenant_id=owner['tenant'], shipment_id=shipment.id, external_event_id=f'{awb}-{day}',
                             reason='ADDRESS_ISSUE', occurred_at=start + timedelta(days=day))
            db.add(event)
            db.flush()
            if not contacted:
                return shipment
            conversation = Conversation(tenant_id=owner['tenant'], ndr_event_id=event.id, state=state, revision=1)
            db.add(conversation)
            db.flush()
            for actor in ('agent', *(['customer'] if replied else [])):
                db.add(Message(tenant_id=owner['tenant'], conversation_id=conversation.id, actor=actor, channel=channel,
                               protected_text='x', created_at=event.occurred_at))
            if action:
                proposal = Proposal(tenant_id=owner['tenant'], conversation_id=conversation.id, revision=1, action=action,
                                    payload={}, confirmation_status='confirmed')
                db.add(proposal)
                db.flush()
                if action == 'reattempt':
                    db.execute(text("""INSERT INTO tms_reattempts VALUES (CAST(:id AS uuid), :t, :awb, '2026-11-12',
                        'morning', :status, :at)"""), {'id': proposal.id, 't': owner['tenant'], 'awb': shipment.awb,
                                                       'status': status, 'at': event.occurred_at + timedelta(minutes=30)})
                else:
                    db.add(TMSOperation(tenant_id=owner['tenant'], proposal_id=proposal.id,
                                        idempotency_key=proposal.id, status=status))
            return shipment

        repeated = add('A', contacted=False)
        add('A', same=repeated, action='reattempt', state='RESOLVED', day=1)
        add('B', action='rto', state='RESOLVED')
        add('C', action='reattempt', status='uncertain', state='AWAITING_CONFIRMATION')
        add('D', replied=False)
        add('E', contacted=False)
        add('F', state='NEEDS_REVIEW', day=3)
        add('G', replied=False, channel='simulator', day=5)
    report = client.get(base + '/analytics?from_date=2026-11-10&to_date=2026-11-20', headers=owner['headers']).json()
    totals = report['totals']
    assert (totals['events'], totals['shipments']) == (8, 7)
    assert [totals[key] for key in ('messaged', 'simulated', 'contacted', 'responded', 'confirmed', 'verified', 'resolved', 'rescued')] == [
        6, 1, 4, 4, 3, 2, 2, 1]
    assert totals['rescue_rate'] == 25.0 and totals['median_minutes'] == 30 and totals['attention'] == 1
    assert totals['cost_per_rescue_paise'] is None  # No genuine call was made, which is not the same as free.
    assert report['potential_savings_rupees'] == [150, 200]
    assert report['outcomes'] == {'reattempt': 1, 'rto': 1, 'pending_verification': 1, 'in_progress': 1,
                                  'not_contacted': 2, 'human_review': 1, 'simulated_only': 1}
    assert sum(day['events'] for day in report['days']) == sum(report['outcomes'].values()) == 8
    one_day = client.get(base + '/analytics?from_date=2026-11-13&to_date=2026-11-13', headers=owner['headers']).json()
    assert one_day['totals']['events'] == 1 and one_day['totals']['rescued'] == 0 and one_day['totals']['median_minutes'] is None
    empty = client.get(base + '/analytics?from_date=2026-12-01&to_date=2026-12-02', headers=owner['headers']).json()
    assert empty['totals']['events'] == 0 and empty['totals']['rescue_rate'] is None and empty['potential_savings_rupees'] is None
    assert client.get(base + '/analytics?from_date=2026-12-02&to_date=2026-12-01', headers=owner['headers']).status_code == 422
    for view, count in (('new', 2), ('verified', 2), ('attention', 1), ('closed', 2), ('simulated', 1), ('', 9)):
        assert client.get(f'{base}/queue?view={view}', headers=owner['headers']).json()['total'] == count, view


def test_a_simulated_message_is_shown_but_never_counted_as_contact(client, owner):
    from app.models import Job
    from app.recovery_outreach import simulate_first_contact
    base, start = f'/api/v1/tenants/{owner["tenant"]}/operations', datetime.now(timezone.utc)
    with SessionLocal.begin() as db:
        shipment = Shipment(tenant_id=owner['tenant'], awb='SIMULATED')
        db.add(shipment)
        db.flush()
        event = NDREvent(tenant_id=owner['tenant'], shipment_id=shipment.id, external_event_id='SIMULATED',
                         reason='ADDRESS_ISSUE', occurred_at=start)
        db.add(event)
        db.flush()
        job = Job(tenant_id=owner['tenant'], kind='ndr_recovery', idempotency_key='SIMULATED', status='running', attempts=1,
                  payload={'event_id': event.id}, due_at=start)
        db.add(job)
        db.flush()
        event_id = event.id
    before = client.get(base + '/analytics', headers=owner['headers']).json()
    with SessionLocal() as db:
        simulate_first_contact(db, db.get(Job, job.id))

    after = client.get(base + '/analytics', headers=owner['headers']).json()
    assert after['totals']['simulated'] == before['totals']['simulated'] + 1
    assert after['now']['simulated'] == before['now']['simulated'] + 1
    for key in ('contacted', 'responded', 'rescued', 'rescue_rate', 'median_minutes'):
        assert after['totals'][key] == before['totals'][key], key
    assert after['now']['awaiting_reply'] == before['now']['awaiting_reply']
    latest = client.get(base + '/activity?limit=1', headers=owner['headers']).json()[0]
    assert (latest['type'], latest['source'], latest['simulated'], latest['event_id']) == (
        'outreach_started', 'simulator', True, event_id)
    rows = client.get(base + '/queue?view=simulated&q=SIMULATED', headers=owner['headers']).json()['items']
    assert [(row['event_id'], row['simulated']) for row in rows] == [(event_id, True)]
    assert client.get(base + '/queue?view=awaiting&q=SIMULATED', headers=owner['headers']).json()['total'] == 0
    assert client.get(base + '/inbox?q=SIMULATED', headers=owner['headers']).json()['items'][0]['simulated'] is True
    assert client.get(base + '/overview', headers=owner['headers']).json()['contacted'] == before['totals']['contacted']


def test_courier_state_separates_a_first_scan_from_a_fault():
    now = datetime.now(timezone.utc)
    row = {'last_batch_success': None, 'last_batch_failure': None, 'last_scan': None, 'success_age': None}
    assert courier_state(False, 900, row) == 'disabled' and courier_state(True, 900, row) == 'not_observed'
    working = {**row, 'last_batch_success': now, 'success_age': 5}
    assert courier_state(True, 900, working) == 'synchronizing'
    assert courier_state(True, 900, {**working, 'last_scan': now}) == 'healthy'
    assert courier_state(True, 900, {**working, 'last_scan': now, 'success_age': 90_000}) == 'stale'
    assert courier_state(True, 900, {**working, 'last_batch_failure': now + timedelta(seconds=1)}) == 'degraded'


def test_public_status_names_no_workspace_or_secret(client, owner, monkeypatch):
    monkeypatch.setattr(settings(), 'tms_tenant_id', owner['tenant'])
    response = client.get('/api/v1/system/status')
    assert response.status_code == 200 and owner['tenant'] not in response.text
    assert response.json()['voice'] == {'state': 'disabled'}


def test_a_slow_sync_visit_ends_as_progress(client, owner, monkeypatch):
    from app import tms_sync
    from app.tms import Event, Page

    class Gateway:
        async def list_events(self, number):
            return Page(page=number, per_page=50, total=500, next_page=number + 1, data=[Event(
                ndr_id=f'{owner["tenant"]}-{number}', awb=f'S{number}', brand='B', reason_code='ADDRESS_ISSUE', attempt_no=1,
                attempted_at=datetime.now(timezone.utc))])

    ticks = iter(range(0, 1000, 4))
    monkeypatch.setattr(tms_sync, 'time', SimpleNamespace(monotonic=lambda: next(ticks)))
    result = asyncio.run(tms_sync.sync(Gateway(), owner['tenant'], 10, seconds=7))
    # Two pages of the scan, and one event from the newest page.
    assert result == {'pages': 2, 'new_events': 3} and tms_sync.checkpoint(owner['tenant']) == 3


def test_messages_saved_together_keep_their_order():
    from app.models import now
    times = [now() for _ in range(2000)]
    assert times == sorted(set(times))


def test_evidence_file_holds_totals_only(client):
    evidence = client.get('/api/v1/system/evidence').json()
    assert {row['mode'] for row in evidence['suites']} == {'live', 'simulated', 'local'} and evidence['limitations']
    for row in evidence['suites']:
        if row['cases'] is None:
            assert row['passed'] is None and row['at'] is None
        else:
            assert row['cases'] == row['passed'] + row['failed'] + row['skipped']
    assert not re.search(r'[\u0900-\u097f\u0b80-\u0bff]|\d{10}|AWB|DLVS', str(evidence))
    # Tests nobody ran must not look passed.
    assert next(row for row in evidence['suites'] if row['id'] == 'telegram-languages')['cases'] is None
    assert next(row for row in evidence['telegram']['checks'] if row['name'].startswith('Hindi'))['proof'] == 'not_run'


def test_an_unsettled_change_stays_visible_after_a_takeover(client):
    guest = Guest(client)
    record = guest.start('lost_response')
    for words in record['suggestions']:
        guest.say(record['conversation_id'], words)
    ownership = f'{guest.base}/conversations/{record["conversation_id"]}/ownership/'
    assert guest.post(ownership + 'takeover', {'reason': 'customer_request'}).json()['owner'] == 'HUMAN'
    rows = [next(row for row in guest.get(f'{guest.base}/operations/{path}').json()['items'] if row['event_id'] == record['event_id'])
            for path in ('queue', 'inbox')]
    assert all(row['uncertain'] for row in rows) and not rows[0]['verified']
    assert guest.get(f'{guest.base}/operations/cases/{record["event_id"]}').json()['uncertain']


def play(guest, scenario, language='en'):
    """One automatic run, as the console drives it."""
    record = guest.post('/api/v1/demo/scenarios', {'scenario': scenario, 'language': language, 'automatic': True})
    assert record.status_code == 201, record.text
    record = record.json()
    for words in record['suggestions']:
        answer = guest.say(record['conversation_id'], words)
        assert answer.status_code == 200, answer.text
    return record, answer.json()['case']


RUN_RESULTS = {'reschedule': 'change_verified', 'wrong_address': 'change_verified', 'cod_not_ready': 'change_verified',
               'prepaid': 'change_verified', 'refused': 'return_verified', 'stop': 'stopped', 'human': 'person'}


@pytest.mark.parametrize('language', ['en', 'hi', 'hinglish', 'ta'])
def test_automatic_runs_finish_and_are_reported_apart_from_every_other_number(client, language):
    guest = Guest(client)
    reads = ('/operations/analytics', '/operations/queue?limit=100', '/operations/queue?view=attention', '/operations/inbox?limit=60',
             '/operations/activity?limit=50', '/operations/brands')

    def numbers():
        found = [guest.get(guest.base + path).json() for path in reads]
        found[0].pop('generated_at')
        return found

    before = numbers()
    assert guest.get('/api/v1/demo/simulations').json()['totals']['runs'] == 0
    assert set(demo.PLAYABLE) == set(RUN_RESULTS)
    for scenario in demo.PLAYABLE:
        demo.guest_turns.clear()
        record, case = play(guest, scenario, language)
        assert case['played'] and case['simulated_courier']['changes_received'] == (0 if scenario == 'human' else 1)
        spoken = [item for item in case['messages'] if item['actor'] == 'customer']
        assert [item['text'] for item in spoken] == record['suggestions'] and {item['channel'] for item in spoken} == {'simulator'}
        assert {item['source'] for item in case['timeline'] if item['actor'] == 'customer'} == {'simulator'}
    report = guest.get('/api/v1/demo/simulations').json()
    assert {row['scenario']: row['result'] for row in report['runs']} == RUN_RESULTS
    assert {row['language'] for row in report['runs']} == {language} and all(row['seconds'] >= 0 for row in report['runs'])
    assert report['totals'] == {'runs': 7, 'simulated_replies': 12, 'change_verified': 4, 'return_verified': 1, 'stopped': 1,
                                'person': 1, 'unfinished': 0}
    assert numbers() == before


def test_a_person_playing_the_customer_is_still_counted_and_not_listed_as_a_run(client):
    guest = Guest(client)
    before = guest.get(guest.base + '/operations/analytics').json()['totals']
    record = guest.start('reschedule')
    for words in record['suggestions']:
        case = guest.say(record['conversation_id'], words).json()['case']
    after = guest.get(guest.base + '/operations/analytics').json()['totals']
    assert not case['played'] and after['contacted'] == before['contacted'] + 1 and after['rescued'] == before['rescued'] + 1
    assert guest.get('/api/v1/demo/simulations').json()['totals']['runs'] == 0


def test_runs_belong_to_one_guest_and_never_to_an_owner(client, owner):
    guest, other = Guest(client), Guest(client)
    record, _ = play(guest, 'stop')
    assert other.get('/api/v1/demo/simulations').json()['runs'] == []
    assert client.get('/api/v1/demo/simulations', headers=owner['headers']).status_code == 403
    body = {'scenario': 'stop', 'language': 'en', 'automatic': True}
    assert client.post('/api/v1/demo/scenarios', json=body, headers=owner['headers']).status_code == 403
    assert guest.post('/api/v1/demo/scenarios', {**body, 'scenario': 'lost_response'}).status_code == 422
    # An owner's parcel is counted whatever its number looks like.
    with SessionLocal.begin() as db:
        db.get(Shipment, owner['shipment']).awb = 'TRYSOWNER'
    base = f'/api/v1/tenants/{owner["tenant"]}/operations'
    assert client.get(base + '/analytics', headers=owner['headers']).json()['totals']['events'] == 1
    assert client.get(base + '/queue', headers=owner['headers']).json()['total'] == 1
    assert guest.post('/api/v1/demo/reset').status_code == 200
    assert guest.get('/api/v1/demo/simulations').json()['runs'] == []
