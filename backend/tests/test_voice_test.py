"""The owner's voice test parcel: what it prepares, what still stops the call, and that nothing is dialled without approval.

Sarvam and Dellivery are doubles. No request leaves the process.
"""
import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select

from app import voice_simulator, web_chat_test
from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.models import Brand, Job, Message, Proposal, TimelineEvent, TMSOperation, VoiceCall, VoiceControl
from app.recovery import INDIA_TIME
from app.worker import run_batch
from test_guest_demo import Guest
from test_telegram import Courier
from voice_fixtures import PHONE, configure

pytestmark = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                                reason='requires explicitly enabled isolated PostgreSQL')
REAL_WINDOW = voice_simulator.next_window


@pytest.fixture
def client():
    with TestClient(app) as value:
        yield value


class VoiceDesk:
    def __init__(self, monkeypatch, client):
        self.world, self.client = Courier(monkeypatch), client
        configure(monkeypatch, self.world.tenant)
        web_chat_test.new_tests.clear()
        self.base = f'/api/v1/tenants/{self.world.tenant}'

    def create(self, **body):
        response = self.client.post(self.base + '/voice-tests', headers=self.world.admin, json=body)
        assert response.status_code == 201, response.text
        return response.json()

    def read(self):
        response = self.client.get(self.base + '/voice-tests', headers=self.world.admin)
        assert response.status_code == 200, response.text
        assert PHONE not in response.text
        return response.json()

    def test(self):
        return self.read()['tests'][0]

    def approve(self, conversation):
        return self.client.post(self.base + '/voice/calls', headers=self.world.admin,
                                json={'conversation_id': conversation, 'recipient': self.read()['recipient']['label']})

    def record_reminder(self):
        self.world.make_due('recovery_reminder')
        run_batch()

    def finish_waiting(self):
        tests = self.read()['tests']
        with SessionLocal.begin() as db:
            for event in db.scalars(select(TimelineEvent).where(TimelineEvent.tenant_id == self.world.tenant,
                                                                TimelineEvent.event_type == 'simulated_reminder')):
                if event.metadata_json['conversation_id'] in {test['conversation_id'] for test in tests}:
                    event.created_at -= timedelta(minutes=settings().voice_response_minutes)

    def calls(self):
        with SessionLocal() as db:
            return db.scalar(select(func.count()).select_from(VoiceCall).where(VoiceCall.tenant_id == self.world.tenant))

    def dispatches(self):
        with SessionLocal() as db:
            return db.scalar(select(func.count()).select_from(Job).where(
                Job.tenant_id == self.world.tenant, Job.kind == 'voice_dispatch'))


@pytest.fixture
def desk(monkeypatch, client):
    return VoiceDesk(monkeypatch, client)


@pytest.mark.parametrize('language', ['en', 'hi', 'hinglish', 'ta'])
@pytest.mark.parametrize('reason', ['CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE'])
def test_a_parcel_waits_for_its_reminder_and_then_for_the_owner(desk, language, reason):
    made = desk.create(language=language, reason=reason)
    test = desk.test()
    assert (test['awb'], test['language'], test['reason']) == (made['awb'], language, reason)
    assert test['waiting'] and test['reminder_due_at'] and not test['blockers'] and not test['callable_now']
    refused = desk.approve(made['conversation_id'])
    assert refused.status_code == 409 and refused.json()['detail']['blockers'] == ['reminder_missing']
    desk.record_reminder()
    test = desk.test()
    assert test['reminder_recorded_at'] and not test['waiting'] and not test['callable_now']
    assert datetime.fromisoformat(test['earliest_at']) > datetime.now(timezone.utc) + timedelta(minutes=19)
    desk.finish_waiting()
    assert desk.test()['callable_now']
    run_batch()
    assert not desk.world.created and not desk.dispatches()  # Ready is not approved.


def test_approval_places_one_call_and_shows_its_record(desk):
    made = desk.create()
    desk.record_reminder()
    desk.finish_waiting()
    call = desk.approve(made['conversation_id'])
    assert call.status_code == 201, call.text
    run_batch()
    assert len(desk.world.created) == 1 and desk.world.created[0]['user_config']['user_phone_number'] == PHONE
    test = desk.test()
    assert test['call'] == {'id': call.json()['id'], 'status': 'accepted'} and not test['callable_now']
    assert desk.approve(made['conversation_id']).status_code == 409
    record = desk.client.get(f'{desk.base}/operations/cases/{made["event_id"]}', headers=desk.world.admin).json()
    types = [event['type'] for event in record['timeline']]
    assert record['web_test'] and {'web_test_created', 'simulated_reminder', 'voice_call'} <= set(types)


def test_the_real_calling_hours_hold(desk, monkeypatch):
    desk.create()
    desk.record_reminder()
    desk.finish_waiting()
    hour = datetime.now(INDIA_TIME).hour
    # Close the window for the present hour, whatever the time of day the suite runs.
    start, end = (hour + 1, 24) if hour < 23 else (0, 23)
    monkeypatch.setattr(voice_simulator, 'next_window', REAL_WINDOW)
    monkeypatch.setattr(settings(), 'voice_window_start_hour', start)
    monkeypatch.setattr(settings(), 'voice_window_end_hour', end)
    test = desk.test()
    assert not test['blockers'] and not test['callable_now']
    assert datetime.fromisoformat(test['earliest_at']) > datetime.now(timezone.utc)


def test_every_other_control_still_stops_the_call(desk, monkeypatch):
    desk.create()
    desk.record_reminder()
    desk.finish_waiting()
    with SessionLocal.begin() as db:
        db.get(Brand, desk.world.brand).policy = {'allow_voice': False}
        db.get(VoiceControl, desk.world.tenant).balance_paise = 16_000
    test = desk.test()
    assert set(test['blockers']) == {'brand_disallows_voice', 'renewal_reserve'} and not test['callable_now']
    with SessionLocal.begin() as db:
        db.get(VoiceControl, desk.world.tenant).paused = True
    assert 'paused' in desk.test()['blockers']
    for approved in ('', f'owner={PHONE},other=+919876500000'):  # The owner is never guessed.
        monkeypatch.setattr(settings(), 'voice_test_allowlist', SecretStr(approved))
        assert desk.read()['recipient'] is None and 'recipient_not_approved' in desk.test()['blockers']


def test_only_an_administrator_of_the_linked_workspace_can_use_it(desk, monkeypatch):
    path, guest = desk.base + '/voice-tests', Guest(desk.client)
    for headers in (desk.world.operator, desk.world.stranger, guest.headers):
        assert desk.client.post(path, headers=headers, json={}).status_code == 403
        assert desk.client.get(path, headers=headers).status_code == 403
    assert guest.post(guest.base + '/voice-tests', {}).status_code == 403
    assert desk.client.post(path, headers=desk.world.admin, json={'phone': PHONE}).status_code == 422
    monkeypatch.setattr(settings(), 'tms_tenant_id', 'other')
    assert desk.client.post(path, headers=desk.world.admin, json={}).status_code == 409
    assert not desk.calls()


def test_a_voice_test_stays_out_of_every_operational_number(desk):
    read = lambda path: desk.client.get(f'{desk.base}/operations/{path}', headers=desk.world.admin).json()
    numbers = lambda: ({k: v for k, v in read('analytics').items() if k != 'generated_at'}, read('overview'),
                       read('queue')['total'], read('activity'), read('brands')[0]['shipments'])
    before = numbers()
    made = desk.create()
    assert numbers() == before
    with SessionLocal.begin() as db:  # A reminder that waits for the next job run is not operational work.
        db.scalar(select(Job).where(Job.idempotency_key == 'reminder:' + made['conversation_id'])).due_at -= timedelta(hours=2)
    assert numbers() == before
    desk.record_reminder()
    desk.finish_waiting()
    assert numbers() == before
    call = desk.approve(made['conversation_id']).json()['id']
    run_batch()
    with SessionLocal.begin() as db:
        row = db.get(VoiceCall, call)
        row.answered_at, row.settled_paise = datetime.now(timezone.utc), 390
    assert numbers() == before


def test_the_cost_of_a_test_call_is_not_a_cost_of_rescuing_customers(desk):
    made = desk.create()
    desk.record_reminder()
    desk.finish_waiting()
    call = desk.approve(made['conversation_id']).json()['id']
    run_batch()
    rescue_customer(desk)
    with SessionLocal.begin() as db:
        db.get(VoiceCall, call).settled_paise = 390
    overview = desk.client.get(f'{desk.base}/operations/overview', headers=desk.world.admin).json()
    assert overview['rescued'] == 1 and overview['call_cost_per_rescue_paise'] == 0


def rescue_customer(desk):
    """An ordinary customer, not a test parcel, whose change was verified."""
    with SessionLocal.begin() as db:
        episode = desk.world.episode
        proposal = Proposal(tenant_id=desk.world.tenant, conversation_id=episode.conversation, revision=1, action='address',
                            payload={}, confirmation_status='confirmed')
        db.add_all([proposal, Message(tenant_id=desk.world.tenant, conversation_id=episode.conversation, actor='customer',
                                      channel='chat', protected_text='CONFIRMED')])
        db.flush()
        db.add(TMSOperation(tenant_id=desk.world.tenant, proposal_id=proposal.id, idempotency_key=proposal.id, status='verified'))
        db.add(TimelineEvent(tenant_id=desk.world.tenant, shipment_id=episode.shipment, event_type='tms_operation',
                             metadata_json={'operation_id': proposal.id, 'status': 'verified'}))
