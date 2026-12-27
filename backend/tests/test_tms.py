import asyncio
from datetime import date

import httpx
import pytest

from app import tms
from app.tms import Attempt, Event, Gateway, TMSError, UncertainWrite, retry_after


@pytest.mark.parametrize('scenario,category,attempts', [
    ('unauthorized', 'authentication', 2),  # once at each sandbox address
    ('forbidden', 'authorization', 1),
    ('server_error', 'transient', 4),
    ('malformed', 'invalid_schema', 1),
    ('pagination', 'invalid_pagination', 1),
    ('timeout', 'transport', 4),
])
def test_read_errors_are_classified_and_bounded(scenario, category, attempts):
    def handler(request):
        if scenario == 'unauthorized':
            return httpx.Response(401)
        if scenario == 'forbidden':
            return httpx.Response(403)
        if scenario == 'server_error':
            return httpx.Response(500)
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


EVENT = dict(ndr_id='ndr-1', awb='awb-1', brand='Pilot', attempt_no=1,
             attempted_at='2026-12-23T00:00:00Z')


@pytest.mark.parametrize('reason', [
    'CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'FUTURE_DELIVERY_REQUESTED',
    'CUSTOMER_REFUSED', 'COD_NOT_READY', 'NEW_PROVIDER_REASON',
])
def test_normalization_preserves_reason_codes_and_missing_optional_field(reason):
    event = Event.model_validate(EVENT | {'reason_code': reason})
    assert event.reason_code == reason
    assert event.payment_mode is None
    assert event.attempted_at.utcoffset().total_seconds() == 0


@pytest.mark.parametrize('field', [*EVENT, 'reason_code'])
def test_normalization_rejects_missing_required_fields(field):
    from pydantic import ValidationError
    data = EVENT | {'reason_code': 'ADDRESS_ISSUE'}
    del data[field]
    with pytest.raises(ValidationError):
        Event.model_validate(data)


def test_retry_after_formats():
    from datetime import datetime, timedelta, timezone
    from email.utils import format_datetime
    future = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=30), usegmt=True)
    assert 25 <= retry_after(future) <= 30
    assert retry_after('5') == 5
    assert retry_after('invalid') == 60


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


STATE = {'awb': 'awb-1', 'status': 'NDR', 'next_attempt': {'date': '2026-12-28', 'slot': 'evening'}}


@pytest.mark.parametrize('issuer', [tms.BASE, tms.OTHER_BASE])
def test_a_key_works_at_the_sandbox_address_that_issued_it(issuer, monkeypatch):
    monkeypatch.setattr(tms, 'other_keys', set())
    hosts, writes = [], []

    def handler(request):
        hosts.append(f'https://{request.url.host}')
        if hosts[-1] != issuer:
            return httpx.Response(401)
        if request.method == 'POST':
            writes.append(request.headers['Idempotency-Key'])
        return httpx.Response(200, json=STATE)

    async def run(write_first):
        async with Gateway('judge-key', Budget(), transport=httpx.MockTransport(handler)) as gateway:
            if write_first:
                await gateway.reattempt('awb-1', Attempt(date=date(2026, 12, 28), slot='evening'), 'op-1')
            assert (await gateway.get_shipment('awb-1')).next_attempt.slot == 'evening'

    asyncio.run(run(True))
    assert writes == ['op-1']
    assert hosts == ([issuer] * 2 if issuer == tms.BASE else [tms.BASE, issuer, issuer])
    hosts.clear()
    asyncio.run(run(False))
    assert hosts == [issuer]


def test_a_lost_write_is_never_sent_to_the_other_address(monkeypatch):
    monkeypatch.setattr(tms, 'other_keys', set())
    hosts = []

    def handler(request):
        hosts.append(request.url.host)
        raise httpx.ReadTimeout('lost', request=request)

    async def run():
        async with Gateway('judge-key', Budget(), transport=httpx.MockTransport(handler)) as gateway:
            with pytest.raises(UncertainWrite):
                await gateway.reattempt('awb-1', Attempt(date=date(2026, 12, 28), slot='evening'), 'op-1')

    asyncio.run(run())
    assert hosts == [httpx.URL(tms.BASE).host]
