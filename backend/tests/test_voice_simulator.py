import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app import voice_simulator
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Brand, Conversation, Job, Membership, Message, NDREvent, Proposal, Shipment, Tenant, TimelineEvent, User
from app.security import issue_token
from app.worker import run_batch


def test_simulator_window_defers_to_next_local_opening():
    now = datetime(2026, 12, 23, 14, tzinfo=timezone.utc)
    assert voice_simulator.next_window(now, 10, 18) == datetime(2026, 12, 24, 4, 30, tzinfo=timezone.utc)


@pytest.mark.skipif(os.environ.get('ARTIOQ_POSTGRES_TESTS') != '1', reason='requires isolated PostgreSQL')
@pytest.mark.parametrize('scenario', ['shared_recovery', 'consent_declined', 'duration_limit', 'provider_busy'])
def test_simulated_call_lifecycle_uses_shared_recovery_and_blocks_external_confirmation(monkeypatch, scenario):
    monkeypatch.setattr(settings(), 'enable_voice', True)
    monkeypatch.setattr(settings(), 'enable_voice_simulator', True)
    monkeypatch.setattr(voice_simulator, 'next_window', lambda value, *_: value)
    with SessionLocal.begin() as db:
        tenant = Tenant(name='Voice fixture')
        user = User(email=f'{uuid4()}@example.invalid', password_hash='unused')
        stranger = User(email=f'{uuid4()}@example.invalid', password_hash='unused')
        db.add_all([tenant, user, stranger])
        db.flush()
        brand = Brand(tenant_id=tenant.id, name='Fixture', policy={'allow_voice': True})
        db.add_all([brand, Membership(tenant_id=tenant.id, user_id=user.id, role='admin')])
        db.flush()
        shipment = Shipment(tenant_id=tenant.id, brand_id=brand.id, awb='VOICE-TEST')
        db.add(shipment)
        db.flush()
        event = NDREvent(tenant_id=tenant.id, shipment_id=shipment.id,
                         external_event_id='voice-test', reason='CUSTOMER_NOT_REACHABLE')
        db.add(event)
        db.flush()
        conversation = Conversation(tenant_id=tenant.id, ndr_event_id=event.id, state='CONTACTED')
        db.add(conversation)
        db.flush()
        db.add(Message(tenant_id=tenant.id, conversation_id=conversation.id,
                       actor='agent', channel='simulator', protected_text='Fixture outreach'))
    auth = {'Authorization': f'Bearer {issue_token(user.id)}'}
    unauthorized = {'Authorization': f'Bearer {issue_token(stranger.id)}'}
    root = f'/api/v1/tenants/{tenant.id}/voice-simulator/calls'
    payload = {'conversation_id': conversation.id, 'synthetic_only': True}
    with TestClient(app) as client:
        assert client.post(root, headers=unauthorized, json=payload).status_code == 403
        assert client.post(root, headers=auth, json=payload).status_code == 409
        with SessionLocal.begin() as db:
            db.add(TimelineEvent(tenant_id=tenant.id, shipment_id=shipment.id, event_type='simulated_reminder',
                                 created_at=datetime.now(timezone.utc) - timedelta(hours=1),
                                 metadata_json={'conversation_id': conversation.id, 'status': 'recorded'}))
        scheduled = client.post(root, headers=auth, json=payload)
        assert scheduled.status_code == 200
        cid = scheduled.json()['id']
        assert client.post(root, headers=auth, json=payload).json()['id'] == cid
        run_batch()
        assert client.get(root, headers=auth).json()[0]['status'] == 'accepted'
        url = f'{root}/{cid}/events'

        def send(kind, transcript=None, key=None):
            data = {'event_id': key or str(uuid4()), 'kind': kind}
            if transcript is not None:
                data['transcript'] = transcript
            return client.post(url, headers=auth, json=data)

        assert send('consent').status_code == 409
        ringing = str(uuid4())
        assert send('ringing', key=ringing).json()['status'] == 'ringing'
        assert send('ringing', key=ringing).json()['status'] == 'ringing'
        if scenario == 'provider_busy':
            assert send('busy').json()['status'] == 'busy'
            assert send('answered').status_code == 409
            return
        assert send('answered').json()['status'] == 'answered'
        assert send('final', 'yes').status_code == 409
        if scenario == 'consent_declined':
            assert send('decline_consent').json()['status'] == 'cancelled'
            assert send('final', 'yes').status_code == 409
            return
        if scenario == 'duration_limit':
            with SessionLocal.begin() as db:
                expiry = db.scalar(select(Job).where(
                    Job.tenant_id == tenant.id, Job.idempotency_key == f'voice-expiry:{cid}',
                ))
                expiry.due_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            run_batch()
            assert client.get(root, headers=auth).json()[0]['status'] == 'completed'
            assert send('consent').status_code == 409
            return
        assert send('consent').json()['status'] == 'active'
        date_phrase = 'tomorrow' if datetime.now(voice_simulator.INDIA_TIME).weekday() == 6 else 'today'
        assert send('partial', f'Reschedule for {date_phrase} morning').json()['status'] == 'active'
        with SessionLocal() as db:
            assert db.scalar(select(Proposal.id).where(Proposal.conversation_id == conversation.id)) is None
        assert 'morning' in send('final', f'Reschedule for {date_phrase} morning').json()['reply']
        assert send('interrupted').json()['status'] == 'active'
        assert 'Confirmation recorded' not in send('final', 'yes').json()['reply']
        assert 'evening' in send('final', f'Reschedule for {date_phrase} evening').json()['reply']
        assert 'Confirmation recorded' in send('final', 'yes').json()['reply']
        with SessionLocal() as db:
            proposal = db.scalar(select(Proposal).where(Proposal.conversation_id == conversation.id))
            assert proposal.confirmation_status == 'superseded'
            assert not db.scalar(select(Proposal.id).where(Proposal.conversation_id == conversation.id,
                                                         Proposal.confirmation_status == 'confirmed'))
        assert send('final', 'செய்தி அனுப்ப வேண்டாம்').json()['status'] == 'cancelled'
        assert send('final', 'yes').status_code == 409
