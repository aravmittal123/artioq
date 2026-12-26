"""Genuine-call lifecycle, eligibility, credit and webhook behaviour against isolated PostgreSQL."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, text

from app import voice_live
from app.config import settings
from app.db import SessionLocal
from app.jobs import claim_due
from app.main import app
from app.models import Conversation, Job, Message, OptOut, Shipment, VoiceCall, VoiceCallEvent, VoiceControl
from app.worker import run_batch
from voice_fixtures import PHONE, Handset, World, add_episode

pytestmark = pytest.mark.skipif(os.environ.get('ARTIOQ_POSTGRES_TESTS') != '1', reason='requires isolated PostgreSQL')


@pytest.fixture
def client():
    with TestClient(app) as value:
        yield value


def schedule(world, client, episode=None, **body):
    return client.post(world.root + '/calls', headers=world.admin, json={
        'conversation_id': (episode or world.episode).conversation, 'recipient': 'owner', **body})


def dispatched(world, client):
    response = schedule(world, client)
    assert response.status_code == 201, response.text
    run_batch()
    return response.json()['id']


def reconcile(world):
    world.make_due('voice_reconcile')
    run_batch()


def jobs(world, kind):
    with SessionLocal() as db:
        return list(db.scalars(select(Job).where(Job.tenant_id == world.tenant, Job.kind == kind)))


def edit(world, **values):
    with SessionLocal.begin() as db:
        for name, value in values.items():
            setattr(db.get(VoiceControl, world.tenant), name, value)


def test_charges_round_up_each_billing_pulse_in_integer_paise():
    assert [voice_live.charge(value) for value in (0, 1, 30_000, 45_000, 55_000, 60_000, 60_001)] == [
        0, 370, 370, 390, 390, 390, 760]
    assert 25 * voice_live.charge(55_000) == 9750


def test_call_is_dispatched_once_and_settled_from_provider_evidence(monkeypatch, client):
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    call = world.call(call_id)
    assert call.status == 'accepted' and call.provider_call_id and call.reserved_paise == 780
    run_batch()
    assert len(world.created) == 1
    sent = world.created[0]
    assert sent['user_config']['user_phone_number'] == PHONE
    assert set(sent['app_config']['agent_variables']) == {'artioq_call_ref', 'artioq_session'}
    world.attempt(call_id)
    reconcile(world)
    call = world.call(call_id)
    assert (call.status, call.duration_ms, call.settled_paise, call.outcome) == ('completed', 54600, 390, 'unresolved')
    shown = client.get(f'{world.root}/calls/{call_id}', headers=world.admin)
    assert shown.json()['mode'] == 'live' and PHONE not in shown.text and '9876543210' not in shown.text
    kinds = [event['kind'] for event in shown.json()['events']]
    assert kinds[:4] == ['scheduled', 'credit_reserved', 'dispatching', 'accepted'] and kinds[-1] == 'completed'


@pytest.mark.parametrize('change,reason', [
    (dict(enable_voice=False), 'voice_disabled'), (dict(voice_provider='disabled'), 'provider_disabled'),
    (dict(sarvam_app_version=0), 'provider_unconfigured'),
    (dict(sarvam_tool_auth_secret=SecretStr('short')), 'provider_unconfigured'),
    (dict(public_base_url='https://localhost:8000'), 'provider_unconfigured'),
    (dict(voice_entitlement_verified=False), 'entitlement_unverified'),
    (dict(voice_tenant_id='other'), 'tenant_not_authorized'), (dict(tms_tenant_id='other'), 'courier_unconfigured'),
    (dict(voice_test_mode=False), 'customer_calling_unsupported'),
    (dict(voice_test_allowlist=SecretStr('')), 'recipient_not_approved'),
    (dict(voice_test_allowlist=SecretStr('owner=+14155550100')), 'recipient_not_approved'),
    (dict(voice_total_budget_paise=779), 'total_budget'), (dict(voice_daily_budget_paise=779), 'daily_budget'),
])
def test_configuration_gates_block_and_record_the_reason(monkeypatch, client, change, reason):
    world = World(monkeypatch, **change)
    response = schedule(world, client)
    assert response.status_code == 409 and reason in response.json()['detail']['blockers']
    assert reason in world.call(response.json()['detail']['call_id']).blockers
    run_batch()
    assert not world.created


@pytest.mark.parametrize('values,reason', [
    (dict(paused=True), 'paused'), (dict(balance_paise=None), 'balance_unknown'),
    (dict(balance_observed_at=datetime(2026, 1, 1, tzinfo=timezone.utc)), 'balance_stale'),
    (dict(balance_paise=700), 'insufficient_balance'), (dict(balance_paise=16_679), 'renewal_reserve'),
    (dict(renewal_at=None), 'renewal_unconfirmed'),
    (dict(renewal_at=datetime(2026, 1, 1, tzinfo=timezone.utc)), 'renewal_unconfirmed'),
])
def test_credit_gates_fail_closed(monkeypatch, client, values, reason):
    world = World(monkeypatch)
    edit(world, **values)
    assert schedule(world, client).json()['detail']['blockers'] == [reason]


def owner_limits(**changes):
    """The values set for the first live call: Rs 7.80 a day and in total, with Rs 159 kept for the number."""
    return dict(voice_daily_budget_paise=780, voice_total_budget_paise=780, voice_renewal_reserve_paise=15_900,
                voice_confirmation_evidence='review', **changes)


@pytest.mark.parametrize('balance,blockers', [
    (4_100, ['renewal_reserve']), (16_679, ['renewal_reserve']), (16_680, None)])
def test_first_call_needs_the_renewal_reserve_and_one_call(monkeypatch, client, balance, blockers):
    world = World(monkeypatch, balance=balance, **owner_limits())
    edit(world, renewal_at=datetime.now(timezone.utc) + timedelta(days=28))
    response = schedule(world, client)
    assert (response.json()['detail']['blockers'] if blockers else response.status_code) == (blockers or 201)
    run_batch()
    assert len(world.created) == (0 if blockers else 1)


def test_owner_budget_allows_exactly_one_connected_call(monkeypatch, client):
    world = World(monkeypatch, **owner_limits())
    call_id = dispatched(world, client)
    world.attempt(call_id)
    reconcile(world)
    assert world.call(call_id).settled_paise == 390
    with SessionLocal.begin() as db:
        other = add_episode(db, world.tenant, world.brand)
    assert {'total_budget', 'daily_budget'} <= set(schedule(world, client, other).json()['detail']['blockers'])
    run_batch()
    assert len(world.created) == 1


def test_agent_version_from_the_environment_reaches_the_request_as_an_integer(monkeypatch, client):
    monkeypatch.setenv('SARVAM_APP_VERSION', '2')
    world = World(monkeypatch, sarvam_app_version=type(settings())().sarvam_app_version)
    dispatched(world, client)
    version = world.created[0]['app_config']['app_version']
    assert version == 2 and type(version) is int


def test_a_guest_cannot_place_or_pay_for_a_call_even_with_voice_on(monkeypatch, client):
    """The guest is refused by role, even if its own workspace were named as the calling workspace."""
    world = World(monkeypatch)
    guest = client.post('/api/v1/demo/session', json={}).json()
    headers = {'Authorization': 'Bearer ' + guest['access_token']}
    tenant = client.get('/api/v1/auth/me', headers=headers).json()['memberships'][0]['tenant_id']
    case = client.post('/api/v1/demo/scenarios', headers=headers, json={'scenario': 'unreachable'}).json()
    monkeypatch.setattr(settings(), 'voice_tenant_id', tenant)
    monkeypatch.setattr(settings(), 'tms_tenant_id', tenant)
    for root, conversation in ((world.root, world.episode.conversation),
                               (f'/api/v1/tenants/{tenant}/voice', case['conversation_id'])):
        assert client.post(root + '/calls', headers=headers, json={
            'conversation_id': conversation, 'recipient': 'owner'}).status_code == 403
        assert client.post(root + '/control', headers=headers, json={
            'paused': False, 'balance_paise': 100_000}).status_code == 403
    started = client.post('/api/v1/demo/voice/calls', headers=headers, json={'language': 'en'})
    assert started.status_code == 201 and started.json()['mode'] == 'simulator'
    run_batch()
    with SessionLocal() as db:
        assert not db.scalar(select(VoiceCall.id).where(VoiceCall.tenant_id == tenant, VoiceCall.mode == 'live'))
        assert not db.scalar(select(Job.id).where(Job.tenant_id == tenant, Job.kind.in_(('voice_dispatch', 'voice_reconcile'))))
        assert db.get(VoiceControl, tenant) is None
    assert not world.created


def change_episode(world, reason):
    with SessionLocal.begin() as db:
        conversation = db.get(Conversation, world.episode.conversation)
        if reason == 'customer_replied':
            db.add(Message(tenant_id=world.tenant, conversation_id=conversation.id, actor='customer',
                           channel='chat', protected_text='CONTINUE'))
        elif reason == 'opted_out':
            db.add(OptOut(tenant_id=world.tenant, customer_ref=world.episode.shipment, scope='shipment'))
        elif reason == 'human_takeover':
            conversation.owner, conversation.state = 'HUMAN', 'HUMAN_OWNED'
        elif reason == 'conversation_state':
            conversation.state = 'CLOSED_REFUSED'
        elif reason == 'ndr_not_active':
            db.get(Shipment, world.episode.shipment).status = 'delivered'
        elif reason == 'brand_disallows_voice':
            db.execute(text("UPDATE brands SET policy='{}' WHERE id=:id"), {'id': world.brand})
        elif reason == 'outreach_missing':
            db.execute(text('DELETE FROM messages WHERE conversation_id=:id'), {'id': conversation.id})
        else:
            db.execute(text('DELETE FROM timeline_events WHERE shipment_id=:id'), {'id': world.episode.shipment})


@pytest.mark.parametrize('reason', ['customer_replied', 'opted_out', 'human_takeover', 'conversation_state',
                                    'ndr_not_active', 'brand_disallows_voice', 'outreach_missing', 'reminder_missing'])
@pytest.mark.parametrize('when', ['before_scheduling', 'before_dispatch'])
def test_episode_changes_block_the_call_at_both_checks(monkeypatch, client, reason, when):
    world = World(monkeypatch)
    if when == 'before_dispatch':
        call_id = schedule(world, client).json()['id']
        change_episode(world, reason)
        run_batch()
    else:
        change_episode(world, reason)
        call_id = schedule(world, client).json()['detail']['call_id']
    call = world.call(call_id)
    assert call.status == 'blocked' and reason in call.blockers and call.reserved_paise == 0
    assert not world.created


def test_response_window_and_calling_hours_defer_dispatch(monkeypatch, client):
    world = World(monkeypatch)
    later = datetime.now(timezone.utc) + timedelta(hours=9)
    monkeypatch.setattr(voice_live, 'permitted_time', lambda _: later)
    call_id = schedule(world, client).json()['id']
    world.make_due('voice_dispatch')
    run_batch()
    assert world.call(call_id).status == 'scheduled' and not world.created
    assert jobs(world, 'voice_dispatch')[0].due_at == later


def test_kill_switch_stops_a_scheduled_call(monkeypatch, client):
    world = World(monkeypatch)
    call_id = schedule(world, client).json()['id']
    assert client.post(world.root + '/control', headers=world.admin, json={'paused': True}).json()['paused']
    run_batch()
    assert world.call(call_id).blockers == ['paused'] and not world.created


def test_scheduled_call_can_be_cancelled_but_dispatched_call_cannot(monkeypatch, client):
    world = World(monkeypatch)
    call_id = schedule(world, client).json()['id']
    url = f'{world.root}/calls/{call_id}/cancel'
    assert client.post(url, headers=world.admin).json()['status'] == 'cancelled'
    run_batch()
    assert not world.created
    second = dispatched(world, client)
    assert client.post(f'{world.root}/calls/{second}/cancel', headers=world.admin).status_code == 409


def test_attempt_limit_and_open_call_limit(monkeypatch, client):
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    assert 'call_already_open' in schedule(world, client).json()['detail']['blockers']
    world.attempt(call_id, connectivity_status='no_answer', end_datetime=None, duration_in_seconds=0)
    reconcile(world)
    assert world.call(call_id).settled_paise == 0
    assert schedule(world, client).json()['detail']['blockers'] == ['attempt_limit']


@pytest.mark.parametrize('fault', ['timeout', 'server_error', 'missing_id'])
def test_lost_response_is_reconciled_without_a_second_call(monkeypatch, client, fault):
    world = World(monkeypatch)

    def fail(request):
        if fault == 'timeout':
            raise httpx.ReadTimeout('synthetic', request=request)
        return httpx.Response(500 if fault == 'server_error' else 200, json={})

    world.on_create = fail
    call_id = dispatched(world, client)
    assert world.call(call_id).status == 'dispatch_uncertain'
    for _ in range(2):
        reconcile(world)
    assert world.call(call_id).status == 'dispatch_uncertain' and world.call(call_id).settled_paise is None
    world.attempt(call_id)
    reconcile(world)
    call = world.call(call_id)
    assert call.status == 'completed' and call.provider_call_id == 'found-' + call_id
    assert len(world.created) == 1


def test_unresolvable_dispatch_goes_to_review_and_keeps_its_reservation(monkeypatch, client):
    world = World(monkeypatch, voice_max_attempts_per_episode=3)
    world.on_create = lambda request: httpx.Response(502, json={})
    call_id = dispatched(world, client)
    for _ in range(8):
        reconcile(world)
    call = world.call(call_id)
    assert (call.status, call.failure) == ('reconciliation_required', 'provider_status_unavailable')
    status = client.get(world.root + '/status', headers=world.admin).json()
    assert status['spent_total_paise'] == status['committed_since_balance_paise'] == 780
    assert 'call_already_open' in schedule(world, client).json()['detail']['blockers']
    url = f'{world.root}/calls/{call_id}/review'
    assert client.post(url, headers=world.admin, json={'action': 'recheck'}).status_code == 200
    for _ in range(8):
        reconcile(world)
    closed = client.post(url, headers=world.admin, json={'action': 'close_at_maximum_charge'}).json()
    assert closed['status'] == 'failed' and closed['settled_paise'] == 780
    assert len(world.created) == 1


@pytest.mark.parametrize('stage', ['before_request', 'after_acceptance'])
def test_worker_crash_never_causes_a_redial(monkeypatch, client, stage):
    world = World(monkeypatch)
    call_id = schedule(world, client).json()['id']

    class Crash(BaseException):
        pass

    def crash(*args, **kwargs):
        raise Crash

    with monkeypatch.context() as patch:
        patch.setattr(voice_live, 'provider' if stage == 'before_request' else 'record_dispatch', crash)
        with pytest.raises(Crash):
            run_batch()
    assert world.call(call_id).status == 'dispatching'
    run_batch()
    assert world.call(call_id).status == 'dispatching'
    with SessionLocal.begin() as db:
        db.execute(text("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE tenant_id=:t AND status='running'"),
                   {'t': world.tenant})
    run_batch()
    call = world.call(call_id)
    assert (call.status, call.failure) == ('dispatch_uncertain', 'worker_interrupted')
    assert len(world.created) == (0 if stage == 'before_request' else 1)
    assert jobs(world, 'voice_reconcile')


def test_database_interruption_during_the_request_keeps_the_provider_result(monkeypatch, client):
    world = World(monkeypatch)

    def drop_connections(request):
        with SessionLocal() as db:
            db.execute(text("""SELECT pg_terminate_backend(pid) FROM pg_stat_activity
                WHERE datname=current_database() AND pid<>pg_backend_pid()"""))
        return httpx.Response(200, json={'attempt_id': 'kept-' + world.tenant})

    world.on_create = drop_connections
    call_id = dispatched(world, client)
    call = world.call(call_id)
    assert call.status == 'accepted' and call.provider_call_id == 'kept-' + world.tenant
    run_batch()
    assert len(world.created) == 1


def test_late_success_from_a_replaced_worker_is_kept(monkeypatch, client):
    world = World(monkeypatch)
    call_id = schedule(world, client).json()['id']
    with SessionLocal() as db:
        [stale] = claim_due(db, voice_live=True)
        assert voice_live.prepare_dispatch(db, stale)
    with SessionLocal.begin() as db:
        db.execute(text("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=:id"), {'id': stale.id})
    run_batch()
    assert world.call(call_id).status == 'dispatch_uncertain' and not world.created
    with SessionLocal() as db:
        voice_live.record_dispatch(db, stale, attempt_id='late-' + call_id)
    call = world.call(call_id)
    assert call.status == 'accepted' and call.provider_call_id == 'late-' + call_id


@pytest.mark.parametrize('status,reason', [(402, 'provider_credit_exhausted'), (401, 'provider_access_denied'),
                                           (403, 'provider_access_denied'), (422, None)])
def test_definite_rejection_releases_credit_and_trips_the_breaker(monkeypatch, client, status, reason):
    world = World(monkeypatch)
    world.on_create = lambda request: httpx.Response(status, json={'detail': PHONE})
    call = world.call(dispatched(world, client))
    assert call.status == 'failed' and call.settled_paise == call.reserved_paise == 0
    control = world.row(VoiceControl, world.tenant)
    assert control.paused == bool(reason) and control.pause_reason == (reason or 'none')
    run_batch()
    assert len(world.created) == 1


def test_rate_limit_retries_are_bounded(monkeypatch, client):
    world = World(monkeypatch)
    world.on_create = lambda request: httpx.Response(429, json={}, headers={'Retry-After': '300'})
    call_id = dispatched(world, client)
    assert world.call(call_id).status == 'scheduled'
    assert jobs(world, 'voice_dispatch')[0].due_at > datetime.now(timezone.utc) + timedelta(seconds=290)
    for _ in range(5):
        world.make_due('voice_dispatch')
        run_batch()
    assert world.call(call_id).status == 'failed' and len(world.created) == 3


def test_two_workers_place_one_call(monkeypatch, client):
    world = World(monkeypatch)
    call_id = schedule(world, client).json()['id']
    barrier = Barrier(2)

    def work(_):
        barrier.wait()
        run_batch()

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(work, range(2)))
    assert len(world.created) == 1 and world.call(call_id).status == 'accepted'


@pytest.mark.parametrize('limit', ['balance', 'total_budget', 'concurrency_limit'])
def test_two_calls_cannot_reserve_the_same_allowance(monkeypatch, client, limit):
    changes = {'balance': dict(balance=15_900 + 780), 'total_budget': dict(voice_total_budget_paise=780),
               'concurrency_limit': {}}[limit]
    world = World(monkeypatch, **{'voice_max_concurrent_calls': 1 if limit == 'concurrency_limit' else 4, **changes})
    with SessionLocal.begin() as db:
        other = add_episode(db, world.tenant, world.brand)
    ids = [schedule(world, client, episode).json()['id'] for episode in (world.episode, other)]
    barrier = Barrier(2)

    def work(_):
        with SessionLocal() as db:
            claimed = claim_due(db, limit=1, voice_live=True)
            barrier.wait()
            return [voice_live.prepare_dispatch(db, job) is not None for job in claimed]

    with ThreadPoolExecutor(2) as pool:
        assert sorted(sum(pool.map(work, range(2)), [])) == [False, True]
    blocked = next(call for call in map(world.call, ids) if call.status == 'blocked')
    assert ({'balance': 'renewal_reserve'}.get(limit, limit)) in blocked.blockers


def test_overrun_is_recorded_and_pauses_calling(monkeypatch, client):
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    world.attempt(call_id, duration_in_seconds=200)
    reconcile(world)
    assert world.call(call_id).settled_paise == 4 * 350 + 7 * 20
    assert world.row(VoiceControl, world.tenant).pause_reason == 'reservation_exceeded'


@pytest.mark.parametrize('case', ['two_attempts', 'other_attempt', 'not_connected_after_consent'])
def test_conflicting_provider_records_go_to_review(monkeypatch, client, case):
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    if case == 'not_connected_after_consent':
        Handset(world, client, call_id).begin()
        world.attempt(call_id, connectivity_status='no_answer')
    elif case == 'other_attempt':
        world.attempt(call_id, attempt_id='forged')
    else:
        world.attempts = [world.attempt(call_id), {**world.attempt(call_id), 'attempt_id': 'second'}]
    reconcile(world)
    call = world.call(call_id)
    assert (call.status, call.failure, call.settled_paise) == (
        'reconciliation_required', 'provider_records_conflict', None)


def test_provider_outage_during_reconciliation_backs_off(monkeypatch, client):
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    monkeypatch.setattr(world, 'sarvam', None)
    monkeypatch.setattr(voice_live, 'provider', lambda: voice_live.SarvamVoice(
        **voice_live.provider_options(), transport=httpx.MockTransport(lambda request: httpx.Response(
            429, json={}, headers={'Retry-After': '900'}))))
    reconcile(world)
    [job] = jobs(world, 'voice_reconcile')
    assert job.status == 'pending' and job.due_at > datetime.now(timezone.utc) + timedelta(seconds=880)
    assert world.call(call_id).status == 'accepted'


# Outcome notifications

def notification(world, call_id, status='connected', **changes):
    config = world.created[-1]['webhook_config']
    return {'attempt_id': world.call(call_id).provider_call_id, 'status': status, 'duration': 16.8,
            'channel_info': {}, 'app_id': 'agent', 'app_version': 1, 'interaction_id': 'x', 'failure_reason': PHONE,
            'final_agent_variables': {'confirmed': 'yes', 'artioq_call_ref': 'forged'},
            'interaction_transcript': [{'role': 'user', 'en_text': 'yes'}], 'webhook_config': config, **changes}


def test_unsigned_notification_only_triggers_an_authenticated_read(monkeypatch, client):
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    for _ in range(3):
        assert client.post('/api/v1/voice/sarvam/events', json=notification(world, call_id)).status_code == 200
    call = world.call(call_id)
    assert call.status == 'accepted' and call.settled_paise is None and call.outcome is None
    with SessionLocal() as db:
        assert db.scalar(text("SELECT count(*) FROM voice_call_events WHERE call_id=:id AND kind='notified_connected'"),
                         {'id': call_id}) == 1
        assert not db.scalar(text('SELECT count(*) FROM proposals WHERE conversation_id=:id'),
                             {'id': world.episode.conversation})
    run_batch()  # The check became due, and the provider has no record yet.
    assert world.call(call_id).status == 'accepted' and not world.writes
    world.attempt(call_id, connectivity_status='busy')
    reconcile(world)
    assert world.call(call_id).status == 'busy'
    late = notification(world, call_id, 'connected', attempt_id='late')
    assert client.post('/api/v1/voice/sarvam/events', json=late).status_code == 200
    run_batch()
    assert world.call(call_id).status == 'busy'


@pytest.mark.parametrize('case', ['no_metadata', 'wrong_token', 'wrong_call', 'unknown_status'])
def test_forged_notifications_are_rejected_without_effect(monkeypatch, client, case):
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    body = notification(world, call_id)
    metadata = dict(body['webhook_config']['metadata'])
    if case == 'no_metadata':
        body['webhook_config'] = {'metadata': None}
    elif case == 'unknown_status':
        body['status'] = 'confirmed'
    else:
        metadata['callback_token' if case == 'wrong_token' else 'artioq_call_ref'] = 'x' * 40
        body['webhook_config'] = {'metadata': metadata}
    response = client.post('/api/v1/voice/sarvam/events', json=body)
    assert response.status_code in {401, 422} and PHONE not in response.text
    with SessionLocal() as db:
        assert not db.scalar(select(VoiceCallEvent.id).where(
            VoiceCallEvent.call_id == call_id, VoiceCallEvent.kind.startswith('notified')))


# Access and separation

def test_console_access_is_tenant_and_role_scoped(monkeypatch, client):
    world = World(monkeypatch)
    call_id = schedule(world, client).json()['id']
    for path in ('/status', '/calls', f'/calls/{call_id}', f'/eligibility/{world.episode.conversation}'):
        assert client.get(world.root + path, headers=world.stranger).status_code == 403
        assert client.get(world.root + path, headers=world.operator).status_code == 200
    body = {'conversation_id': world.episode.conversation, 'recipient': 'owner'}
    for path, data in (('/calls', body), ('/control', {'paused': False}), (f'/calls/{call_id}/cancel', None),
                       (f'/calls/{call_id}/review', {'action': 'recheck'})):
        assert client.post(world.root + path, headers=world.operator, json=data).status_code == 403
    other = World(monkeypatch)
    assert client.get(f'{other.root}/calls/{call_id}', headers=other.admin).status_code == 404
    assert client.post(f'{other.root}/calls/{call_id}/cancel', headers=other.admin).status_code == 404
    assert schedule(other, client, world.episode).status_code == 404


def test_arbitrary_destinations_are_not_accepted(monkeypatch, client):
    world = World(monkeypatch)
    assert schedule(world, client, recipient='+919999999999').status_code == 422
    assert schedule(world, client, phone='+919999999999').status_code == 422
    assert 'recipient_not_approved' in schedule(world, client, recipient='friend').json()['detail']['blockers']
    status = client.get(world.root + '/status', headers=world.admin)
    assert status.json()['recipients'] == [{'label': 'owner', 'masked': '+91********10'}]
    assert not any(value in status.text for value in (PHONE, 'canary'))


def test_simulator_and_live_calls_stay_separate(monkeypatch, client):
    world = World(monkeypatch, enable_voice_simulator=True)
    call_id = dispatched(world, client)
    simulator = f'/api/v1/tenants/{world.tenant}/voice-simulator/calls'
    assert client.get(simulator, headers=world.admin).json() == []
    event = {'event_id': '6f0c1c3e-3c7c-4a55-9b0a-0d9a5f0f7a11', 'kind': 'ringing'}
    assert client.post(f'{simulator}/{call_id}/events', headers=world.admin, json=event).status_code == 404
    simulated = client.post(simulator, headers=world.admin, json={
        'conversation_id': world.episode.conversation, 'synthetic_only': True}).json()
    assert simulated['mode'] == 'simulator' and simulated['id'] != call_id
    assert [row['id'] for row in client.get(world.root + '/calls', headers=world.admin).json()] == [call_id]
    assert client.get(f"{world.root}/calls/{simulated['id']}", headers=world.admin).status_code == 404
    assert world.call(simulated['id']).provider is None


def test_defaults_cannot_place_a_call():
    fields = type(settings()).model_fields
    assert {name: fields[name].default for name in (
        'enable_voice', 'voice_provider', 'voice_entitlement_verified', 'voice_test_mode',
        'voice_confirmation_evidence', 'voice_total_budget_paise', 'voice_daily_budget_paise')} == {
        'enable_voice': False, 'voice_provider': 'disabled', 'voice_entitlement_verified': False,
        'voice_test_mode': True, 'voice_confirmation_evidence': 'review', 'voice_total_budget_paise': 0,
        'voice_daily_budget_paise': 0}


def test_stored_rows_never_contain_the_number_or_tokens(monkeypatch, client, caplog):
    caplog.set_level('DEBUG')
    world = World(monkeypatch)
    call_id = dispatched(world, client)
    session = world.created[0]['app_config']['agent_variables']['artioq_session']
    world.attempt(call_id, connectivity_status='failed')
    reconcile(world)
    with SessionLocal() as db:
        stored = json.dumps([db.scalar(text(f"SELECT json_agg(t)::text FROM {table} t WHERE tenant_id=:t"),
                                       {'t': world.tenant}) for table in ('voice_calls', 'jobs', 'timeline_events')])
    for value in (PHONE, '9876543210', session, 'canary'):
        assert value not in stored + caplog.text
    assert world.call(call_id).failure == 'provider_reported_failure'
