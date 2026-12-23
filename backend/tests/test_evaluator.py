import json
import os
from datetime import datetime
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import evaluator
from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.recovery import INDIA_TIME
from app.tms import Gateway

pytestmark = pytest.mark.skipif(
    os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
    reason='requires explicitly enabled isolated PostgreSQL',
)


def test_evaluator_contract_scope_and_durable_reschedule(monkeypatch):
    config = settings()
    monkeypatch.setattr(config, 'enable_eval_api', True)
    monkeypatch.setattr(config, 'eval_credential_key', type(config.eval_credential_key)(Fernet.generate_key().decode()))
    suffix = uuid4().hex
    first_key, second_key = f'first-{suffix}', f'second-{suffix}'
    awb = f'eval-{suffix}'
    remote_state = {first_key: None, second_key: None}
    writes = []
    today = datetime.now(INDIA_TIME).date()

    class Budget:
        async def acquire(self, *, bulk):
            pass

    def handler(request):
        key = request.headers['Authorization'].split(' ', 1)[1]
        assert key in remote_state
        if request.url.path == '/v1/ndr':
            assert request.url.params['awb'] == awb
            event = dict(ndr_id=awb, awb=awb, brand='test', reason_code='FUTURE_DELIVERY_REQUESTED',
                         attempt_no=1, attempted_at='2026-12-23T00:00:00Z')
            return httpx.Response(200, json=dict(data=[event], page=1, per_page=50, total=1, next_page=None))
        if request.method == 'POST':
            payload = json.loads(request.content)
            remote_state[key] = {field: payload[field] for field in ('date', 'slot')}
            writes.append((key, request.headers['Idempotency-Key']))
        return httpx.Response(200, json=dict(awb=awb, status='open', next_attempt=remote_state[key]))

    monkeypatch.setattr(evaluator, 'gateway_for',
                        lambda key: Gateway(key, Budget(), transport=httpx.MockTransport(handler)))
    with TestClient(app) as client:
        endpoint = '/api/eval/conversations'
        bad = client.post(endpoint, json={'awb': '!', 'tms_api_key': first_key})
        assert bad.status_code == 422 and first_key not in bad.text
        def start(key):
            r = client.post(endpoint, json={'awb': awb, 'tms_api_key': key})
            assert r.status_code == 200, r.text
            assert set(r.json()) == {'conversation_id', 'messages'}
            assert set(r.json()['messages'][0]) == {'text'}
            assert 'later delivery' in r.json()['messages'][0]['text']
            assert key not in r.text
            return r.json()['conversation_id']
        first, second = start(first_key), start(second_key)
        assert first != second and start(first_key) == first
        with SessionLocal() as db:
            rows = db.execute(text("""SELECT e.sealed_key,c.tenant_id FROM eval_sessions e
                JOIN conversations c ON c.id=e.conversation_id WHERE e.conversation_id IN (:a,:b)"""),
                {'a': first, 'b': second}).all()
        assert len({row.tenant_id for row in rows}) == 2
        assert all(key not in row.sealed_key for row in rows for key in (first_key, second_key))
        first_turn = f'{endpoint}/{first}/messages'
        second_turn = f'{endpoint}/{second}/messages'
        assert client.post(second_turn, json={'text': 'yes'}).status_code == 200
        assert not writes
        day = 'tomorrow' if today.weekday() == 6 else 'today'
        reply = client.post(first_turn, json={'text': f'Please reschedule for {day} morning'})
        assert 'morning' in reply.json()['messages'][0]['text']
        assert not writes
        for _ in range(2):
            reply = client.post(first_turn, json={'text': 'हाँ'})
            assert set(reply.json()) == {'messages'}
            assert 'कूरियर' in reply.json()['messages'][0]['text']
        assert len(writes) == 1 and writes[0][0] == first_key
        assert remote_state[first_key]['slot'] == 'morning' and remote_state[second_key] is None
        with SessionLocal() as db:
            assert db.scalar(text('SELECT state FROM conversations WHERE id=:id'), {'id': first}) == 'RESOLVED'
        assert client.post(f'{endpoint}/{uuid4()}/messages', json={'text': 'yes'}).status_code == 404
        monkeypatch.setattr(config, 'enable_eval_api', False)
        assert client.post(first_turn, json={'text': 'yes'}).status_code == 404
