import asyncio
import json

import httpx
import pytest

from app import evaluator
from app.config import settings
from app.nvidia import NvidiaProvider, suggest_clarification
from app.recovery_intent import Intent, interpret
from test_unseen_phrasing import Courier, postgres


@pytest.mark.parametrize('mode', ['valid', 'malformed', 'quota', 'timeout'])
def test_nvidia_output_and_fallback(mode):
    def handler(request):
        assert request.headers['Authorization'] == 'Bearer fake'
        assert json.loads(request.content)['model'] == 'test-model'
        if mode == 'timeout':
            raise httpx.ReadTimeout('mock', request=request)
        if mode == 'quota':
            return httpx.Response(429)
        result = dict(primary='prepaid', secondary=[], negated=[], language='en',
                      needs_clarification=False)
        content = json.dumps(result) if mode == 'valid' else '{broken'
        return httpx.Response(200, json={'choices': [{'message': {'content': content}}]})

    provider = NvidiaProvider('fake', 'test-model', transport=httpx.MockTransport(handler))
    result, remote = asyncio.run(provider.interpret_synthetic('Send a payment link'))
    assert result.primary == 'prepaid'
    assert remote == (mode == 'valid')


def test_complex_turn_hint_sends_only_fixed_enums_and_ignores_new_actions():
    message = 'Update address, 77 Private Lane, and send payment link to name@example.com'
    local = interpret(message)
    called = []

    def handler(request):
        sent = json.loads(json.loads(request.content)['messages'][1]['content'])
        assert sent == {'language': 'en', 'possible_intents': ['address_update', 'prepaid'],
                        'negated_intents': [], 'has_slot': False, 'has_date': False,
                        'has_pincode': False}
        primary = 'address_update' if not called else 'rto'
        called.append(primary)
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(
            dict(primary=primary, secondary=[], negated=[], language='en', needs_clarification=False)
        )}}]})

    provider = NvidiaProvider('fake', 'test-model', transport=httpx.MockTransport(handler))
    assert asyncio.run(suggest_clarification(local, provider)) == Intent.ADDRESS
    assert asyncio.run(suggest_clarification(local, provider)) is None

def test_configured_nemotron_uses_short_advisory_and_records_reported_usage():
    model = 'nvidia/nemotron-3.5-super-vl-120b-a12b'

    def handler(request):
        payload = json.loads(request.content)
        assert payload['chat_template_kwargs'] == {'enable_thinking': False}
        assert payload['max_tokens'] == 128
        return httpx.Response(200, json={
            'usage': {'prompt_tokens': 111, 'completion_tokens': 28},
            'choices': [{'message': {'content': '{"primary":"address_update","language":"en"}'}}],
        })

    provider = NvidiaProvider('fake', model, transport=httpx.MockTransport(handler))
    result = asyncio.run(suggest_clarification(interpret('Change my address and send a payment link'), provider))
    assert result == Intent.ADDRESS
    assert provider.last_status == 200
    assert provider.usage['input_tokens'] == 111
    assert provider.usage['output_tokens'] == 28


def choice(label):
    return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({'primary': label, 'language': 'en'})}}]})


@postgres
@pytest.mark.parametrize('answer,expected', [
    (lambda: choice('prepaid'), ['healthy']),
    (lambda: choice('rto'), ['degraded']),  # A real answer that names something the customer did not ask for.
    (lambda: httpx.Response(200, json={'choices': []}), ['degraded']),
    (lambda: httpx.Response(401), ['degraded']), (lambda: httpx.Response(429), ['degraded']),
    (lambda: httpx.Response(503), ['degraded']),
])
def test_health_turns_healthy_only_after_a_usable_provider_answer(monkeypatch, answer, expected):
    seen = []
    monkeypatch.setattr(settings(), 'enable_nvidia_clarification', True)
    monkeypatch.setattr(evaluator, 'observe', lambda component, status: seen.append((component, status)))
    monkeypatch.setattr(evaluator, 'NvidiaProvider', lambda *_: NvidiaProvider(
        'fake', 'test-model', transport=httpx.MockTransport(lambda request: answer())))
    courier = Courier(monkeypatch)
    courier.talk('tomorrow morning')
    assert seen == []  # A clear request never asks the model, so it says nothing about its health.
    replies = Courier(monkeypatch).talk('Should I pay online or reschedule?')
    assert seen == [('ai_clarification', status) for status in expected]
    assert ('prepaid link first' in replies[0]) == (expected == ['healthy'])
    assert courier.writes == []
