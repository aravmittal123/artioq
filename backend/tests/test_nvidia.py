import asyncio
import json

import httpx
import pytest

from app.nvidia import NvidiaProvider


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
