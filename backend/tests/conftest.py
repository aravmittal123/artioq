import pytest
import httpx
import os
if os.environ.get('ARTIOQ_POSTGRES_TESTS') != '1':
    os.environ['DATABASE_URL'] = 'sqlite://'
os.environ['APP_SECRET_KEY'] = 'test-secret-only'


@pytest.fixture(autouse=True)
def no_external_requests(monkeypatch):
    """A missed double must fail here instead of reaching a real courier, voice or model provider."""
    async def refuse(self, request):
        raise AssertionError(f'Unexpected external request to {request.url.host}')

    monkeypatch.setattr(httpx.AsyncHTTPTransport, 'handle_async_request', refuse)
