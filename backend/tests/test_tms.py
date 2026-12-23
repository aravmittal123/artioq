import asyncio
from datetime import date

import httpx
import pytest

from app.tms import Attempt, Gateway, TMSError, UncertainWrite


@pytest.mark.parametrize('scenario,category,attempts', [
    ('unauthorized', 'authentication', 1),
    ('malformed', 'invalid_schema', 1),
    ('pagination', 'invalid_pagination', 1),
    ('timeout', 'transport', 4),
])
def test_read_errors_are_classified_and_bounded(scenario, category, attempts):
    def handler(request):
        if scenario == 'unauthorized':
            return httpx.Response(401)
        if scenario == 'malformed':
            return httpx.Response(200, headers={'Content-Type': 'application/json'}, content=b'{')
        if scenario == 'pagination':
            return httpx.Response(200, json={
                'data': [], 'page': 1, 'per_page': 50, 'total': 100, 'next_page': 1,
            })
        raise httpx.ReadTimeout('simulated', request=request)

    async def run():
        budget = Budget()
        async with Gateway('synthetic', budget, transport=httpx.MockTransport(handler),
                           jitter=lambda *_: 0) as gateway:
            with pytest.raises(TMSError) as error:
                await gateway.list_events()
        assert error.value.category == category
        assert budget.calls == attempts

    asyncio.run(run())


class Budget:
    def __init__(self):
        self.calls = 0
        self.waits = []

    async def acquire(self, *, bulk):
        self.calls += 1

    async def cooldown(self, seconds):
        self.waits.append(seconds)


def test_read_retries_share_budget():
    async def run():
        budget = Budget()

        def handler(request):
            assert request.headers['Authorization'] == 'Bearer synthetic'
            if budget.calls == 1:
                return httpx.Response(500)
            if budget.calls == 2:
                return httpx.Response(429, headers={'Retry-After': '5'})
            return httpx.Response(200, json={
                'data': [], 'page': 1, 'per_page': 50, 'total': 0, 'next_page': None,
            })

        async with Gateway('synthetic', budget, transport=httpx.MockTransport(handler),
                           jitter=lambda *_: 0) as gateway:
            assert (await gateway.list_events()).next_page is None
        assert budget.calls == 3
        assert budget.waits == [5]

    asyncio.run(run())


def test_lost_write_response_is_not_retried():
    async def run():
        budget = Budget()
        calls = []

        def handler(request):
            calls.append(request.method)
            if request.method == 'POST':
                assert request.headers['Idempotency-Key'] == 'disposable-test'
                raise httpx.ReadTimeout('mock response loss', request=request)
            return httpx.Response(200, json={
                'awb': 'test', 'status': 'open', 'next_attempt': {'date': '2026-12-24', 'slot': 'morning'},
            })

        attempt = Attempt(date=date(2026, 12, 24), slot='morning')
        async with Gateway('synthetic', budget, transport=httpx.MockTransport(handler)) as gateway:
            with pytest.raises(UncertainWrite):
                await gateway.reattempt('test', attempt, 'disposable-test')
            assert (await gateway.get_shipment('test')).next_attempt == attempt
        assert calls == ['POST', 'GET']

    asyncio.run(run())
