"""Sign-in, request limits, response headers and console recovery metrics."""
import importlib
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import main, evaluator
from app.config import settings
from app.db import SessionLocal, engine
from app.models import User
from app.security import passwords
from app.web_security import MAX_BODY_BYTES, Throttle

postgres = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                              reason='requires explicitly enabled isolated PostgreSQL')


@pytest.fixture
def client():
    main.sign_in_failures.clear()
    evaluator.new_sessions.clear()
    with TestClient(main.app) as value:
        yield value
    main.sign_in_failures.clear()
    evaluator.new_sessions.clear()


@postgres
def test_repeated_sign_in_failures_are_paused_for_that_account_only(client):
    emails = [f'{uuid4()}@example.invalid' for _ in range(2)]
    with SessionLocal.begin() as db:
        db.add_all([User(email=email, password_hash=passwords.hash('right-password')) for email in emails])

    def sign_in(email, password):
        return client.post('/api/v1/auth/login', json={'email': email, 'password': password}).status_code

    assert sign_in(emails[0], 'right-password') == 200
    assert [sign_in(emails[0].upper(), 'wrong') for _ in range(10)] == [401] * 10
    assert sign_in(emails[0], 'right-password') == 429
    assert sign_in(emails[1], 'right-password') == 200


@postgres
def test_unknown_accounts_cost_a_password_check_and_look_the_same(client, monkeypatch):
    checked = []

    class Recorder:
        def verify(self, password, digest):
            checked.append(digest)
            return passwords.verify(password, digest)

    monkeypatch.setattr(main, 'passwords', Recorder())
    response = client.post('/api/v1/auth/login', json={'email': f'{uuid4()}@example.invalid', 'password': 'x'})
    assert (response.status_code, response.json()) == (401, {'detail': 'Invalid credentials'})
    assert checked == [main.UNKNOWN_USER_HASH]


def test_oversized_requests_are_refused(client):
    assert client.post('/api/v1/auth/login', content=b'x' * (MAX_BODY_BYTES + 1)).status_code == 413

    def chunks():
        for _ in range(MAX_BODY_BYTES // 65_536 + 2):
            yield b'x' * 65_536

    assert client.post('/api/v1/auth/login', content=chunks()).status_code in {400, 413}


def test_responses_carry_security_headers(client):
    headers = client.get('/api/v1/system/info').headers
    assert headers['X-Content-Type-Options'] == 'nosniff' and headers['X-Frame-Options'] == 'DENY'
    assert headers['Referrer-Policy'] == 'no-referrer' and headers['Cache-Control'] == 'no-store'


def test_production_hides_the_api_schema_and_sends_a_content_policy(monkeypatch):
    monkeypatch.setattr(settings(), 'app_env', 'production')
    try:
        with TestClient(importlib.reload(main).app) as client:
            assert client.get('/openapi.json').status_code == 404
            assert client.get('/docs').status_code == 404
            headers = client.get('/health').headers
            assert "default-src 'self'" in headers['Content-Security-Policy']
            assert headers['Strict-Transport-Security']
    finally:
        monkeypatch.undo()
        importlib.reload(main)


@pytest.mark.skipif(not main.web_root.is_dir(), reason='requires a built frontend')
@pytest.mark.parametrize('path', ['/try', '/try?case=x', '/start', '/app/queue'])
def test_pages_open_directly_from_their_address(client, path):
    response = client.get(path)
    assert response.status_code == 200 and '<div id="root">' in response.text


def test_new_evaluator_sessions_are_limited(client, monkeypatch):
    monkeypatch.setattr(settings(), 'enable_eval_api', True)
    for _ in range(evaluator.new_sessions.limit):
        evaluator.new_sessions.hit('all')
    response = client.post('/api/eval/conversations', json={'awb': 'A1', 'tms_api_key': 'k'})
    assert response.status_code == 429


def test_throttle_forgets_old_hits_and_bounds_its_memory(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr('app.web_security.time.monotonic', lambda: clock[0])
    throttle = Throttle(limit=2, seconds=10, max_keys=3)
    throttle.hit('a')
    throttle.hit('a')
    assert throttle.blocked('a') and not throttle.blocked('b')
    clock[0] += 11
    assert not throttle.blocked('a') and 'a' not in throttle.hits
    for key in range(50):
        throttle.hit(key)
    assert len(throttle.hits) == 3


def test_blank_dashboard_values_fall_back_to_defaults(monkeypatch):
    from app.config import Settings
    for name in ('VOICE_MAX_CALL_SECONDS', 'SARVAM_APP_VERSION', 'TMS_SYNC_INTERVAL_SECONDS', 'ENABLE_VOICE', 'VOICE_PROVIDER'):
        monkeypatch.setenv(name, '')
    value = Settings(_env_file=None)
    assert (value.voice_max_call_seconds, value.tms_sync_interval_seconds, value.enable_voice) == (60, 0, False)
