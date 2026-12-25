"""Web chat, courier opt-out, scheduled sync and same-key retries against a stateful courier double."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app import courier_opt_out, worker
from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.models import Conversation, Job, OptOut, TimelineEvent
from app.tms import Event, Gateway, TMSError, UncertainWrite
from voice_fixtures import World

postgres = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                              reason='requires explicitly enabled isolated PostgreSQL')


def day_word():
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    return 'tomorrow' if (today + timedelta(days=1)).weekday() != 6 else 'today'


class Chat:
    def __init__(self, monkeypatch, client):
        self.world, self.client = World(monkeypatch), client
        self.token = uuid4().hex
        with SessionLocal.begin() as db:
            conversation = db.get(Conversation, self.world.episode.conversation)
            conversation.customer_token_hash = sha256(self.token.encode()).hexdigest()
            conversation.customer_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        self.url = f'/api/v1/customer/recovery/{self.world.episode.conversation}'
        self.headers = {'Authorization': f'Bearer {self.token}'}

    def view(self):
        response = self.client.get(self.url, headers=self.headers)
        assert response.status_code == 200
        return response.json()

    def say(self, words, proposal=None):
        proposal = proposal or self.view()['proposal_id']
        response = self.client.post(self.url + '/messages', headers=self.headers, json={'text': words, 'proposal_id': proposal})
        assert response.status_code == 200, response.text
        return response.json()

    def job(self):
        with SessionLocal() as db:
            return db.scalar(select(Job).where(Job.tenant_id == self.world.tenant, Job.kind == 'tms_opt_out'))

    def events(self):
        with SessionLocal() as db:
            return [row.metadata_json['status'] for row in db.scalars(select(TimelineEvent).where(
                TimelineEvent.shipment_id == self.world.episode.shipment, TimelineEvent.event_type == 'courier_opt_out',
            ).order_by(TimelineEvent.created_at))]

    def run_job(self, monkeypatch):
        """Run the queued job the way the worker does, against the same courier double."""
        monkeypatch.setattr(settings(), 'enable_tms_reconciliation', True)
        monkeypatch.setattr(courier_opt_out, 'Gateway', lambda key, budget: Gateway(
            key, Budget(), transport=httpx.MockTransport(self.world.dellivery), jitter=lambda *_: 0))
        with SessionLocal.begin() as db:
            db.query(Job).filter(Job.tenant_id != self.world.tenant).update({'status': 'cancelled'})
            db.query(Job).filter(Job.tenant_id == self.world.tenant, Job.kind != 'tms_opt_out').update({'status': 'cancelled'})
        self.world.make_due('tms_opt_out')
        return worker.run_batch()


class Budget:
    async def acquire(self, *, bulk):
        pass

    async def cooldown(self, _):
        pass


@pytest.fixture
def client():
    with TestClient(app) as value:
        yield value


@postgres
@pytest.mark.parametrize('request_text,answer,action', [
    (f'Please deliver {day_word()} evening', 'Yes please', 'reattempt'),
    ('Address is wrong. It is Plot 4, Nehru Colony, near Metro Station, pincode 110006', 'yes correct', 'address'),
    ('Can I pay by UPI instead of cash?', 'Yes, send me the link', 'payment-mode'),
    ("I don't want it, please cancel", 'Yes, cancel it', 'rto'),
])
def test_web_chat_completes_every_action_with_one_verified_write(monkeypatch, client, request_text, answer, action):
    chat = Chat(monkeypatch, client)
    offered = chat.say(request_text)
    assert offered['proposal']['action'] == action and not chat.world.writes
    assert chat.view()['offer']
    # An old or invented proposal id never confirms the current offer.
    assert chat.say(answer, proposal=str(uuid4()))['decision'] == 'CONTINUE' and not chat.world.writes
    done = chat.say(answer)
    assert done['decision'] == 'CONFIRMED' and done['verified']
    assert [write[0] for write in chat.world.writes] == [action]
    view = chat.view()
    assert view['operation'] == 'verified' and view['offer'] is None and view['state'] == 'RESOLVED'


@postgres
def test_web_chat_for_an_unlinked_tenant_waits_for_an_operator(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    monkeypatch.setattr(settings(), 'tms_tenant_id', str(uuid4()))
    chat.say(f'Please deliver {day_word()} evening')
    assert chat.say('yes')['decision'] == 'CONFIRMED' and not chat.world.writes
    chat.say('STOP')
    assert chat.job() is None and not chat.world.writes


@postgres
def test_stop_is_sent_once_and_later_turns_change_nothing(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    assert chat.say('STOP')['decision'] == 'STOP_CONTACT'
    chat.say('STOP')
    chat.say(f'deliver {day_word()} evening')
    assert [write[0] for write in chat.world.writes] == ['opt-out']
    assert chat.job().status == 'completed' and chat.events() == ['reserved', 'verified']


@postgres
def test_unclear_opt_out_is_checked_by_reading_and_never_sent_again(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    chat.world.on_write = lambda _: (False, httpx.Response(500, json={}))
    chat.say('STOP')
    with SessionLocal() as db:
        assert db.scalar(select(OptOut.id).where(OptOut.customer_ref == chat.world.episode.shipment))
    for _ in range(3):
        chat.run_job(monkeypatch)
    assert len(chat.world.writes) == 1
    assert chat.job().status == 'failed' and chat.events() == ['reserved', 'requires_human_review']


@postgres
def test_lost_opt_out_response_is_verified_by_the_job(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    chat.world.on_write = lambda _: (True, httpx.Response(502, json={}))
    monkeypatch.setattr(Gateway, 'get_shipment', unavailable := refuse_reads(Gateway.get_shipment))
    chat.say('STOP')
    assert chat.job().status == 'pending'
    unavailable.open = True
    chat.run_job(monkeypatch)
    assert len(chat.world.writes) == 1 and chat.job().status == 'completed'


def refuse_reads(original):
    async def read(self, awb):
        if not read.open:
            raise TMSError('transient', 503)
        return await original(self, awb)
    read.open = False
    return read


@postgres
def test_rate_limited_opt_out_is_sent_later_by_the_job(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    chat.world.on_write = lambda _: (False, httpx.Response(429, json={}))
    chat.say('STOP')
    assert chat.job().payload['dispatched'] is False
    chat.world.on_write = None
    chat.run_job(monkeypatch)
    assert chat.job().status == 'completed'
    assert len({write[3] for write in chat.world.writes}) == 1 and len(chat.world.writes) == 2


@postgres
def test_two_opt_out_senders_dispatch_once(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    monkeypatch.setattr('app.evaluator.notify_courier', skip)
    chat.say('STOP')

    async def both():
        async def one():
            async with Gateway('key', Budget(), transport=httpx.MockTransport(chat.world.dellivery)) as gateway:
                return await courier_opt_out.send_opt_out(gateway, chat.world.tenant, chat.world.episode.shipment,
                                                          chat.world.episode.awb)
        return await asyncio.gather(one(), one())

    asyncio.run(both())
    assert len(chat.world.writes) == 1 and chat.job().status == 'completed'


async def skip(*_):
    return False


@pytest.mark.parametrize('statuses,retry,outcome,calls', [
    ([500, 200], False, 'uncertain', 1), ([500, 200], True, 'ok', 2), ([429, 200], True, 'ok', 2),
    ([500, 422], True, 'uncertain', 2), ([422], True, 'validation', 1), ([500] * 4, True, 'uncertain', 4),
])
def test_failed_writes_are_resent_only_when_approved_and_always_with_the_same_key(monkeypatch, statuses, retry, outcome, calls):
    monkeypatch.setattr(settings(), 'tms_retry_writes', retry)
    keys, queue = [], list(statuses)

    def handle(request):
        keys.append(request.headers['Idempotency-Key'])
        return httpx.Response(queue.pop(0), json={'awb': 'A1', 'status': 'NDR', 'next_attempt': None, 'opted_out': True})

    async def send():
        async with Gateway('key', Budget(), transport=httpx.MockTransport(handle), jitter=lambda *_: 0) as gateway:
            return await gateway.opt_out('A1', 'operation-1')

    if outcome == 'ok':
        assert asyncio.run(send()).opted_out
    else:
        with pytest.raises(UncertainWrite if outcome == 'uncertain' else TMSError) as error:
            asyncio.run(send())
        assert isinstance(error.value, UncertainWrite) == (outcome == 'uncertain')
    assert len(keys) == calls and set(keys) == {'operation-1'}


def test_courier_contact_details_are_dropped_at_the_boundary():
    event = Event.model_validate({
        'ndr_id': 'n', 'awb': 'A1', 'brand': 'B', 'reason_code': 'R', 'attempt_no': 1, 'attempted_at': '2026-12-23T00:00:00Z',
        'customer': {'name': 'Synthetic Name', 'phone': '+910000000000', 'preferred_language': 'ta'}})
    assert event.preferred_language == 'ta'
    assert 'Synthetic' not in repr(event) and '+91' not in event.model_dump_json()
    for unknown in (None, 'fr', 7, {'x': 1}):
        assert Event.model_validate(event.model_dump() | {'customer': {'preferred_language': unknown}}).preferred_language is None


@postgres
def test_scheduler_runs_sync_only_when_it_is_due(monkeypatch, client):
    world, pages = World(monkeypatch), []

    async def sync(max_pages, seconds=None):
        pages.append(max_pages)
        return {'pages': 1, 'new_events': 0}

    monkeypatch.setattr(worker, 'sync_configured_tenant', sync)
    assert worker.run_scheduled_sync() == 'disabled'
    monkeypatch.setattr(settings(), 'tms_sync_interval_seconds', 600)
    assert worker.run_scheduled_sync() == 'success'
    with SessionLocal.begin() as db:
        db.execute(text("INSERT INTO tms_checkpoints(tenant_id,next_page,last_success) VALUES (:t,1,clock_timestamp())"),
                   {'t': world.tenant})
    assert worker.run_scheduled_sync() == 'current'
    with SessionLocal.begin() as db:
        db.execute(text('UPDATE tms_checkpoints SET next_page=3 WHERE tenant_id=:t'), {'t': world.tenant})
    assert worker.run_scheduled_sync() == 'success' and pages == [10, 10]

    async def fail(*_):
        raise TMSError('transient', 503)

    monkeypatch.setattr(worker, 'sync_configured_tenant', fail)
    assert worker.run_scheduled_sync() == 'failed'


@postgres
def test_evaluator_credentials_work_without_a_dedicated_key(monkeypatch):
    from pydantic import SecretStr
    from app.eval_credentials import credential_cipher
    monkeypatch.setattr(settings(), 'eval_credential_key', SecretStr(''))
    sealed = credential_cipher().encrypt(b'value')
    assert credential_cipher().decrypt(sealed) == b'value'
    monkeypatch.setattr(settings(), 'app_secret_key', 'another-secret')
    with pytest.raises(Exception):
        credential_cipher().decrypt(sealed)
    # A pasted value that is not a Fernet key must not switch the evaluator off.
    monkeypatch.setattr(settings(), 'eval_credential_key', SecretStr('not-a-fernet-key'))
    assert credential_cipher().decrypt(credential_cipher().encrypt(b'value')) == b'value'


@postgres
def test_overview_counts_only_verified_rescues(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    path = f'/api/v1/tenants/{chat.world.tenant}/operations'
    before = client.get(path + '/overview', headers=chat.world.admin).json()
    assert (before['rescued'], before['median_minutes_to_rescue'], before['call_cost_per_rescue_paise']) == (0, None, None)
    chat.say(f'Please deliver {day_word()} evening')
    assert client.get(path + '/overview', headers=chat.world.admin).json()['rescued'] == 0
    chat.say('Yes please')
    after = client.get(path + '/overview', headers=chat.world.admin).json()
    assert (after['contacted'], after['rescued'], after['rescued_percent'], after['resolved_percent']) == (1, 1, 100.0, 100.0)
    assert after['median_minutes_to_rescue'] >= 0 and after['call_cost_per_rescue_paise'] == 0
    for language, total in (('en', 1), ('ta', 0)):
        assert client.get(path + f'/queue?language={language}', headers=chat.world.admin).json()['total'] == total
    assert client.get(path + '/overview', headers=chat.world.stranger).status_code == 403


@postgres
def test_a_confirmed_return_is_resolved_but_not_rescued(monkeypatch, client):
    chat = Chat(monkeypatch, client)
    chat.say("I don't want it, please cancel")
    chat.say('Yes, cancel it')
    value = client.get(f'/api/v1/tenants/{chat.world.tenant}/operations/overview', headers=chat.world.admin).json()
    assert value['resolved'] == 1 and value['rescued'] == 0


@postgres
def test_one_scheduler_visit_finishes_every_due_job(monkeypatch, client):
    world = World(monkeypatch)
    monkeypatch.setattr(settings(), 'enable_tms_reconciliation', True)  # This limits each batch to one job.
    monkeypatch.setattr(settings(), 'cron_job_token', 'scheduler-token')
    with SessionLocal.begin() as db:
        db.query(Job).update({'status': 'cancelled'})
        db.add_all([Job(tenant_id=world.tenant, kind='heartbeat', idempotency_key=f'beat-{number}',
                        due_at=datetime.now(timezone.utc)) for number in range(4)])
    response = client.post('/internal/run-jobs', headers={'Authorization': 'Bearer scheduler-token'})
    assert response.json() == {'completed': 4, 'failed': 0, 'sync': 'disabled'}
