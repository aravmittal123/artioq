"""Requires a migrated, isolated PostgreSQL database explicitly selected for tests."""
import asyncio
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal, engine
from app.models import Shipment, Tenant
from app.tms import Attempt, Event, Page, ShipmentState, UncertainWrite
from app.tms_sync import checkpoint, persist_page, sync
from app.tms_health import integration_state, record_health
from app.tms_writes import reconcile_reattempt, submit_reattempt

pytestmark = pytest.mark.skipif(
    os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
    reason='requires explicitly enabled isolated PostgreSQL',
)


def make_tenant():
    with SessionLocal.begin() as db:
        tenant = Tenant(name='fault test')
        db.add(tenant)
    return tenant.id


def test_simulated_first_contact_is_persistent_and_idempotent():
    from app.models import Conversation, Job, Message, NDREvent
    from app.recovery_outreach import simulate_first_contact

    tenant = make_tenant()
    with SessionLocal.begin() as db:
        shipment = Shipment(tenant_id=tenant, awb='outreach')
        db.add(shipment)
        db.flush()
        event = NDREvent(tenant_id=tenant, shipment_id=shipment.id,
                         external_event_id='outreach', reason='ADDRESS_ISSUE')
        db.add(event)
        db.flush()
        job = Job(tenant_id=tenant, kind='ndr_recovery', idempotency_key='outreach',
                  payload={'event_id': event.id}, due_at=datetime.now(timezone.utc),
                  status='running', attempts=1)
        db.add(job)
    with SessionLocal() as db:
        simulate_first_contact(db, job)
        simulate_first_contact(db, job)
        assert db.query(Conversation).filter_by(tenant_id=tenant, state='CONTACTED').count() == 1
        assert db.query(Message).filter_by(tenant_id=tenant, channel='simulator').one().protected_text.startswith(
            'The courier couldn’t locate')


def test_customer_confirmation_and_opt_out_gate_operator_write():
    from datetime import timedelta
    from fastapi.testclient import TestClient
    from app.main import app
    from app.models import Job, Membership, NDREvent, User
    from app.security import issue_token
    from app.voice_session import customer_voice_session
    from app.worker import run_batch
    from uuid import UUID

    tenant = make_tenant()
    with SessionLocal.begin() as db:
        user = User(email=f'{uuid4()}@example.invalid', password_hash='unused')
        shipment = Shipment(tenant_id=tenant, awb='phase3-customer')
        db.add_all([user, shipment])
        db.flush()
        db.add(Membership(tenant_id=tenant, user_id=user.id, role='operator'))
        event = NDREvent(tenant_id=tenant, shipment_id=shipment.id,
                         external_event_id='customer-test', reason='CUSTOMER_NOT_REACHABLE')
        db.add(event)
    date_value = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    if date_value.weekday() == 6:
        date_value += timedelta(days=1)
    operator = {'Authorization': 'Bearer ' + issue_token(user.id)}
    path = f'/api/v1/tenants/{tenant}/recovery/{event.id}/reattempt'
    with TestClient(app) as client:
        created = client.post(path, headers=operator, json={'date': date_value.isoformat(), 'slot': 'morning'})
        assert created.status_code == 200
        proposal = created.json()
        chat = f'/api/v1/customer/recovery/{proposal["conversation_id"]}/messages'
        customer = {'Authorization': 'Bearer ' + proposal['customer_token']}
        write = f'/api/v1/tenants/{tenant}/tms/reattempts/{proposal["proposal_id"]}'
        with SessionLocal.begin() as db:
            db.query(Job).filter_by(tenant_id=tenant, kind='recovery_reminder').update({
                Job.due_at: datetime.now(timezone.utc) - timedelta(seconds=1),
            })
        run_batch()
        run_batch()
        history = client.get(chat.removesuffix('/messages'), headers=customer).json()['history']
        assert [item['channel'] for item in history] == ['chat', 'simulator']
        assert client.post(write, headers=operator).status_code == 409
        ownership = f'/api/v1/tenants/{tenant}/conversations/{proposal["conversation_id"]}/ownership'
        assert client.post(ownership + '/takeover', headers=operator).json()['owner'] == 'HUMAN'
        assert client.post(chat, headers=customer, json={
            'text': 'yes', 'proposal_id': proposal['proposal_id'],
        }).json()['decision'] == 'CONTINUE'
        assert client.post(ownership + '/release', headers=operator).json()['owner'] == 'AI'
        timeline = f'/api/v1/tenants/{tenant}/shipments/{shipment.id}/timeline'
        events = client.get(timeline, headers=operator).json()
        assert [event['data']['owner'] for event in events if event['type'] == 'ownership_changed'] == ['AI', 'HUMAN']
        assert client.post(chat, headers=customer, json={
            'text': 'yes', 'proposal_id': proposal['proposal_id'],
        }).json()['decision'] == 'CONTINUE'
        proposal = client.post(path, headers=operator, json={'date': date_value.isoformat(),
                                                             'slot': 'morning'}).json()
        chat = f'/api/v1/customer/recovery/{proposal["conversation_id"]}/messages'
        customer = {'Authorization': 'Bearer ' + proposal['customer_token']}
        write = f'/api/v1/tenants/{tenant}/tms/reattempts/{proposal["proposal_id"]}'
        # On a Sunday the first delivery day is tomorrow.
        today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
        day = 'today' if date_value == today else 'tomorrow'
        correction = client.post(chat, headers=customer, json={'text': f'Please reschedule for {day} evening'})
        replacement = correction.json()['proposal']
        assert replacement['slot'] == 'evening' and replacement['date'] == date_value.isoformat()
        assert client.post(chat, headers=customer, json={
            'text': 'yes', 'proposal_id': proposal['proposal_id'],
        }).json()['decision'] == 'CONTINUE'
        proposal['proposal_id'] = replacement['proposal_id']
        write = f'/api/v1/tenants/{tenant}/tms/reattempts/{proposal["proposal_id"]}'

        class Speech:
            calls = 0

            async def transcribe(self, audio, language):
                self.calls += 1
                assert language == 'hi'
                return 'हाँ।'

            async def synthesize(self, text, language):
                return text.encode()

        speech = Speech()
        voice = customer_voice_session(speech, speech, conversation_id=proposal['conversation_id'],
                                       token=proposal['customer_token'], proposal_id=UUID(proposal['proposal_id']))
        with pytest.raises(PermissionError):
            asyncio.run(voice.respond(proposal['conversation_id'], b'audio', 'hi', consent=False, final=True))
        with pytest.raises(ValueError):
            asyncio.run(voice.respond(proposal['conversation_id'], b'audio', 'hi', consent=True))
        assert speech.calls == 0
        reply = asyncio.run(voice.respond(proposal['conversation_id'], b'audio', 'hi', consent=True, final=True))
        assert 'पुष्टि' in reply.decode()
        assert client.get(chat.removesuffix('/messages'), headers=customer).json()['confirmation_status'] == 'confirmed'
        assert client.post(chat, headers=customer, json={'text': 'STOP'}).json()['decision'] == 'STOP_CONTACT'
        assert client.post(write, headers=operator).status_code == 409
        assert client.post(path, headers=operator, json={
            'date': date_value.isoformat(), 'slot': 'morning',
        }).status_code == 409
    with SessionLocal() as db:
        assert db.scalar(text("SELECT count(*) FROM opt_outs WHERE tenant_id=:t"), {'t': tenant}) == 1


def test_shared_quota_concurrency_cooldown_and_recovery():
    from app.tms_sync import PostgresBudget
    key = str(uuid4())
    first, second = (PostgresBudget(key, 'test') for _ in range(2))
    with ThreadPoolExecutor(max_workers=8) as pool:
        waits = list(pool.map(lambda i: (first if i % 2 else second)._update(30), range(35)))
    assert waits.count(0) == 30
    assert sum(value > 0 for value in waits) == 5
    first._update(30, 120)
    assert second._update(30) > 60
    with SessionLocal.begin() as db:
        db.execute(text("""UPDATE tms_reservations SET reserved_at=clock_timestamp()-interval '61 seconds'
            WHERE scope=:scope"""), {'scope': first.scope})
    assert second._update(30) > 0
    with SessionLocal.begin() as db:
        db.execute(text("""UPDATE tms_quota SET cooldown=clock_timestamp()-interval '1 second'
            WHERE scope=:scope"""), {'scope': first.scope})
    assert second._update(30) == 0


def test_persisted_health_success_degraded_and_recovered():
    tenant = make_tenant()

    def snapshot():
        with SessionLocal() as db:
            return db.execute(text('SELECT * FROM tms_health WHERE tenant_id=:t'),
                              {'t': tenant}).mappings().one_or_none()

    assert integration_state(snapshot()) == 'unknown'
    record_health(tenant, success=True, requests=1)
    assert integration_state(snapshot()) == 'healthy'
    record_health(tenant, success=False, requests=2, rate_limited=1, retries=1)
    degraded = snapshot()
    assert integration_state(degraded) == 'degraded'
    assert degraded['requests'] == 3 and degraded['rate_limited'] == degraded['retries'] == 1
    record_health(tenant, success=True)
    recovered = snapshot()
    assert integration_state(recovered) == 'healthy'
    assert recovered['last_batch_failure'] == degraded['last_batch_failure']


def test_page_rollback_then_concurrent_resume():
    tenant = make_tenant()
    assert checkpoint(tenant) == 1
    event = Event(ndr_id='event', awb='shipment', brand='brand', reason_code='test',
                  attempt_no=1, attempted_at=datetime.now(timezone.utc))
    page = Page(data=[event], page=1, per_page=50, total=2, next_page=2)
    invalid = page.model_copy(update={'data': [
        event, event.model_copy(update={'ndr_id': 'x' * 121}),
    ]})
    from sqlalchemy.exc import DataError
    with pytest.raises((DataError, IntegrityError)):
        persist_page(tenant, invalid, 1)
    assert checkpoint(tenant) == 1
    with SessionLocal() as db:
        assert db.scalar(text('SELECT count(*) FROM shipments WHERE tenant_id=:t'), {'t': tenant}) == 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: persist_page(tenant, page, 1), range(2)))
    assert results.count(1) == results.count(None) == 1
    assert checkpoint(tenant) == 2
    replay = page.model_copy(update={'page': 2, 'next_page': None})
    assert persist_page(tenant, replay, 2) == 0
    with SessionLocal() as db:
        assert db.scalar(text('SELECT count(*) FROM jobs WHERE tenant_id=:t'), {'t': tenant}) == 1
        assert db.scalar(text('SELECT duplicates FROM tms_health WHERE tenant_id=:t'), {'t': tenant}) == 1


def test_concurrent_write_loss_then_read_only_recovery():
    tenant = make_tenant()
    operation = uuid4()
    attempt = Attempt(date=date.today(), slot='morning')
    with SessionLocal.begin() as db:
        db.add(Shipment(tenant_id=tenant, awb='synthetic'))

    class Courier:
        writes = 0

        async def reattempt(self, *_):
            self.writes += 1
            raise UncertainWrite('transport')

        async def get_shipment(self, awb):
            return ShipmentState(awb=awb, status='open', next_attempt=attempt)

    courier = Courier()

    async def run():
        async def submit():
            return await submit_reattempt(courier, tenant, 'synthetic', attempt, operation)
        assert await asyncio.gather(submit(), submit()) == ['uncertain', 'uncertain']
        assert await reconcile_reattempt(courier, tenant, operation) == 'observed_match'

    asyncio.run(run())
    assert courier.writes == 1


def test_each_visit_reads_the_newest_failures_without_moving_the_scan():
    tenant, asked = make_tenant(), []

    class Feed:
        newest = 1

        async def list_events(self, number):
            asked.append(number)
            names = [f'{tenant}-{number}'] if number < 9 else [f'{tenant}-9-{n}' for n in range(self.newest)]
            return Page.model_validate({'page': number, 'per_page': 50, 'total': 400 + self.newest,
                'next_page': number + 1 if number < 9 else None, 'data': [dict(
                    ndr_id=name, awb=name, brand='Test', reason_code='test', attempt_no=1,
                    attempted_at='2026-12-23T00:00:00Z') for name in names]})

    feed = Feed()
    assert checkpoint(tenant) == 1
    assert asyncio.run(sync(feed, tenant, 2)) == {'pages': 2, 'new_events': 3}
    feed.newest = 3  # Two more deliveries fail, far ahead of the scan.
    assert asyncio.run(sync(feed, tenant, 2)) == {'pages': 2, 'new_events': 4}
    assert asked == [1, 9, 2, 3, 9, 4] and checkpoint(tenant) == 5


def test_worker_second_interval_and_graceful_restart():
    tenant = make_tenant()
    worker_code = """
import signal, threading
import httpx
from app import tms_sync, worker
from app.tms import Gateway

def reply(request):
    page = int(request.url.params['page'])
    event = dict(ndr_id=f'worker-{page}', awb=f'worker-{page}', brand='Test',
                 reason_code='test', attempt_no=1, attempted_at='2026-12-23T00:00:00Z')
    return httpx.Response(200, json=dict(data=[event], page=page, per_page=50,
                                       total=5000, next_page=page+1))
tms_sync.Gateway = lambda *args, **kw: Gateway(*args, transport=httpx.MockTransport(reply), **kw)
def stop_on_input():
    input()
    signal.raise_signal(signal.SIGTERM)
threading.Thread(target=stop_on_input, daemon=True).start()
worker.run()
"""
    env = os.environ | {'TMS_TENANT_ID': tenant, 'TMS_API_KEY': f'test-{tenant}',
                        'TMS_SYNC_INTERVAL_SECONDS': '1'}

    def run_until(expected):
        with subprocess.Popen([sys.executable, '-c', worker_code], env=env,
                              stdin=subprocess.PIPE, text=True) as worker:
            try:
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and worker.poll() is None:
                    if checkpoint(tenant) >= expected:
                        break
                    time.sleep(0.1)
                else:
                    pytest.fail(f'worker did not reach checkpoint {expected}')
                assert checkpoint(tenant) == expected
                worker.communicate('\n', timeout=8)
                assert worker.returncode == 0
            finally:
                if worker.poll() is None:
                    worker.kill()

    run_until(21)
    # Move the test key's reservations past the rolling window without sleeping a minute.
    from app.config import settings
    from app.tms_sync import PostgresBudget
    scope = PostgresBudget(env['TMS_API_KEY'], settings().app_secret_key).scope
    with SessionLocal.begin() as db:
        db.execute(text("""UPDATE tms_reservations SET reserved_at=clock_timestamp()-interval '61 seconds'
            WHERE scope=:scope"""), {'scope': scope})
    run_until(31)
    with SessionLocal() as db:
        assert db.scalar(text('SELECT count(*) FROM ndr_events WHERE tenant_id=:t'), {'t': tenant}) == 31  # And the newest page.


def test_hard_exit_before_page_commit_and_after_write_dispatch():
    tenant = make_tenant()
    assert checkpoint(tenant) == 1
    operation = uuid4()
    with SessionLocal.begin() as db:
        db.add(Shipment(tenant_id=tenant, awb='crash-write'))
    env = os.environ | {'CRASH_TEST_TENANT': tenant, 'CRASH_TEST_OPERATION': str(operation)}
    for code in ("""
import os
from sqlalchemy import event
from sqlalchemy.orm import Session
from app.tms import Page
from app.tms_sync import persist_page
@event.listens_for(Session, 'before_commit')
def kill(session):
    os._exit(73)
persist_page(os.environ['CRASH_TEST_TENANT'],
             Page(data=[], page=1, per_page=50, total=50, next_page=2), 1)
""", """
import asyncio, os
from datetime import date
from uuid import UUID
from app.tms import Attempt
from app.tms_writes import submit_reattempt
class Courier:
    async def reattempt(self, *_):
        os._exit(73)
asyncio.run(submit_reattempt(Courier(), os.environ['CRASH_TEST_TENANT'], 'crash-write',
                           Attempt(date=date.today(), slot='morning'),
                           UUID(os.environ['CRASH_TEST_OPERATION'])))
"""):
        assert subprocess.run([sys.executable, '-c', code], env=env, timeout=15).returncode == 73
    assert checkpoint(tenant) == 1

    class NeverDispatch:
        async def reattempt(self, *_):
            pytest.fail('recovery dispatched a second write')

    assert asyncio.run(submit_reattempt(NeverDispatch(), tenant, 'crash-write',
                                       Attempt(date=date.today(), slot='morning'), operation)) == 'uncertain'
