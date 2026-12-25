"""Synthetic episode and Sarvam/Dellivery doubles for genuine-call tests. No request leaves the process."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import httpx
from pydantic import SecretStr

from app import evaluator, voice_live, voice_simulator
from app.config import settings
from app.db import SessionLocal
from app.models import (Brand, Conversation, Job, Membership, Message, NDREvent, Shipment, Tenant, TimelineEvent, User,
                        VoiceCall, VoiceControl)
from app.recovery import INDIA_TIME
from app.sarvam import SarvamVoice
from app.security import issue_token
from app.tms import Gateway

PHONE = '+919876543210'
TOOL_SECRET = 'tool-secret-canary-' + 'x' * 32
TOOL_AUTH = {'Authorization': f'Bearer {TOOL_SECRET}'}


def day_word():
    """The courier does not deliver on Sunday."""
    return 'tomorrow' if datetime.now(INDIA_TIME).weekday() == 6 else 'today'


def configure(monkeypatch, tenant_id, **changes):
    values = dict(
        enable_voice=True, voice_provider='sarvam', voice_entitlement_verified=True, voice_test_mode=True,
        voice_test_allowlist=SecretStr(f'owner={PHONE}'), voice_tenant_id=tenant_id,
        voice_confirmation_evidence='transcript', voice_max_call_seconds=60, voice_max_attempts_per_episode=1,
        voice_max_concurrent_calls=1, voice_daily_budget_paise=10_000, voice_total_budget_paise=10_000,
        voice_renewal_reserve_paise=15_900, public_base_url='https://artioq.example.com',
        sarvam_api_key=SecretStr('sarvam-key-canary'), sarvam_org_id='org', sarvam_workspace_id='ws',
        sarvam_app_id='agent', sarvam_app_version=1, sarvam_connection_id='Vobiz-1',
        sarvam_agent_phone_number=SecretStr('+918000000000'), sarvam_tool_auth_secret=SecretStr(TOOL_SECRET),
        tms_tenant_id=tenant_id, tms_api_key=SecretStr('tms-key-canary'), enable_tms_reconciliation=False,
        enable_outreach_simulator=False)
    for name, value in {**values, **changes}.items():
        monkeypatch.setattr(settings(), name, value)
    monkeypatch.setattr(voice_simulator, 'next_window', lambda value, *_: value)


def add_episode(db, tenant_id, brand_id, *, language='en', reason='CUSTOMER_NOT_REACHABLE'):
    shipment = Shipment(tenant_id=tenant_id, brand_id=brand_id, awb=f'V-{uuid4().hex}', payment_mode='COD')
    db.add(shipment)
    db.flush()
    event = NDREvent(tenant_id=tenant_id, shipment_id=shipment.id, external_event_id=uuid4().hex, reason=reason)
    db.add(event)
    db.flush()
    conversation = Conversation(tenant_id=tenant_id, ndr_event_id=event.id, state='CONTACTED', language=language)
    db.add(conversation)
    db.flush()
    db.add_all([
        Message(tenant_id=tenant_id, conversation_id=conversation.id, actor='agent', channel='simulator',
                protected_text='Fixture outreach'),
        TimelineEvent(tenant_id=tenant_id, shipment_id=shipment.id, event_type='simulated_reminder',
                      created_at=datetime.now(timezone.utc) - timedelta(hours=1),
                      metadata_json={'conversation_id': conversation.id, 'status': 'recorded'})])
    return SimpleNamespace(conversation=conversation.id, shipment=shipment.id, awb=shipment.awb, event=event.id)


class World:
    """One tenant, one approved handset, a Sarvam double and a stateful Dellivery double."""

    def __init__(self, monkeypatch, *, balance=30_000, **changes):
        now = datetime.now(timezone.utc)
        with SessionLocal.begin() as db:
            # Leftover due jobs from other tests must not be claimed by this one.
            db.query(Job).filter(Job.kind.in_(('voice_dispatch', 'voice_reconcile')),
                                 Job.status.in_(('pending', 'running'))).update({'status': 'cancelled'})
            tenant = Tenant(name='Live voice fixture')
            self_user = User(email=f'{uuid4()}@example.invalid', password_hash='unused')
            operator = User(email=f'{uuid4()}@example.invalid', password_hash='unused')
            stranger = User(email=f'{uuid4()}@example.invalid', password_hash='unused')
            db.add_all([tenant, self_user, operator, stranger])
            db.flush()
            brand = Brand(tenant_id=tenant.id, name='Fixture', policy={'allow_voice': True})
            db.add_all([brand, Membership(tenant_id=tenant.id, user_id=self_user.id, role='admin'),
                        Membership(tenant_id=tenant.id, user_id=operator.id, role='operator')])
            db.flush()
            db.add(VoiceControl(tenant_id=tenant.id, paused=False, pause_reason='none', balance_paise=balance,
                                balance_observed_at=now, renewal_at=now + timedelta(days=20)))
            self.tenant, self.brand = tenant.id, brand.id
            self.episode = add_episode(db, tenant.id, brand.id)
        self.admin, self.operator, self.stranger = ({'Authorization': f'Bearer {issue_token(user.id)}'}
                                                    for user in (self_user, operator, stranger))
        self.root = f'/api/v1/tenants/{self.tenant}/voice'
        self.created, self.attempts, self.on_create = [], [], None
        self.courier, self.writes, self.on_write = {}, [], None
        configure(monkeypatch, self.tenant, **changes)

        async def quiet(_):
            pass

        monkeypatch.setattr(voice_live, 'provider', lambda: SarvamVoice(
            **voice_live.provider_options(), transport=httpx.MockTransport(self.sarvam), sleep=quiet))
        monkeypatch.setattr(evaluator, 'gateway_for', lambda key: Gateway(
            key, Budget(), transport=httpx.MockTransport(self.dellivery)))

    def sarvam(self, request):
        if request.method == 'POST':
            self.created.append(json.loads(request.content))
            if self.on_create:
                return self.on_create(request)
            return httpx.Response(200, json={'attempt_id': f'a-{len(self.created)}-{self.tenant}'})
        return httpx.Response(200, json={'items': self.attempts, 'total': len(self.attempts), 'limit': 20,
                                         'offset': 0, 'next_page_uri': '', 'prev_page_uri': ''})

    def dellivery(self, request):
        parts = request.url.path.split('/')
        if parts[2] == 'pincodes':
            return httpx.Response(200, json={'pincode': parts[3], 'valid': True, 'serviceable': True})
        state = self.courier.setdefault(parts[3], {
            'awb': parts[3], 'status': 'open', 'next_attempt': None, 'payment_mode': 'COD',
            'address': {'line1': '1 Old Road', 'landmark': '', 'city': 'Delhi', 'pincode': '110001'}})
        if request.method == 'POST':
            body = json.loads(request.content)
            self.writes.append((parts[4], parts[3], body, request.headers['Idempotency-Key']))
            apply, response = True, None
            if self.on_write:
                apply, response = self.on_write(request)
            if apply:
                state.update({'reattempt': lambda: {'next_attempt': {k: body[k] for k in ('date', 'slot')}},
                              'address': lambda: {'address': body},
                              'payment-mode': lambda: {'payment_mode': 'PREPAID_PENDING',
                                                       'payment_link': 'https://pay.example/link-canary'},
                              'opt-out': lambda: {'opted_out': True},
                              'rto': lambda: {'status': 'RTO_CONFIRMED'}}[parts[4]]())
            if response is not None:
                return response
        return httpx.Response(200, json=state)

    def attempt(self, call_id, **changes):
        ended = datetime.now(timezone.utc).replace(tzinfo=None)
        row = {'attempt_id': self.call(call_id).provider_call_id or 'found-' + call_id, 'interaction_id': None,
               'connectivity_status': 'connected', 'duration_in_seconds': 54.6, 'user_contact': PHONE,
               'end_datetime': ended.isoformat(), 'failure_reason': f'vobiz: {PHONE}'}
        self.attempts = [{**row, **changes}]
        return self.attempts[0]

    def call(self, call_id):
        with SessionLocal() as db:
            return db.get(VoiceCall, call_id)

    def row(self, model, item):
        with SessionLocal() as db:
            return db.get(model, item)

    def make_due(self, kind=None):
        with SessionLocal.begin() as db:
            jobs = db.query(Job).filter(Job.tenant_id == self.tenant, Job.status == 'pending')
            (jobs.filter(Job.kind == kind) if kind else jobs).update(
                {'due_at': datetime.now(timezone.utc) - timedelta(seconds=1)})


class Budget:
    async def acquire(self, *, bulk):
        pass

    async def cooldown(self, _):
        pass


class Handset:
    """Drives the tool endpoints as the provider would, with a growing platform transcript."""

    def __init__(self, world, client, call_id, *, structured=True):
        self.world, self.client, self.structured = world, client, structured
        self.session = world.created[-1]['app_config']['agent_variables']['artioq_session']
        self.interaction, self.turns, self.call_id = f'20261224/{uuid4()}', [], call_id

    def post(self, tool, **body):
        transcript = [dict(turn) for turn in self.turns] if self.structured else None
        return self.client.post(f'/api/v1/voice/sarvam/{tool}', headers=TOOL_AUTH, json={
            'session': self.session, 'interaction_id': self.interaction,
            **({} if transcript is None else {'transcript': transcript}), **body})

    def hear(self, response):
        assert response.status_code == 200, response.text
        self.turns.append({'role': 'agent', 'content': response.json()['say']})
        return response.json()

    def begin(self, answer='available'):
        self.turns += [{'role': 'agent', 'content': 'Automated delivery assistant. Can you talk?'},
                       {'role': 'user', 'content': 'ok'}]
        return self.hear(self.post('begin', answer=answer))

    def say(self, words, **extra):
        self.turns.append({'role': 'user', 'content': words})
        return self.hear(self.post('turn', **{'utterance': words, **extra}))
