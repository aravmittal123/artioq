import asyncio
import json

import httpx
import pytest

from app.nvidia import NvidiaProvider, suggest_clarification
from app.recovery_intent import Intent, interpret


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
