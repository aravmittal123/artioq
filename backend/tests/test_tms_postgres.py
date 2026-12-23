"""Requires a migrated, isolated PostgreSQL database explicitly selected for tests."""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal, engine
from app.models import Shipment, Tenant
from app.tms import Attempt, Event, Page, ShipmentState, UncertainWrite
from app.tms_sync import checkpoint, persist_page
from app.tms_writes import reconcile_reattempt, submit_reattempt

pytestmark = pytest.mark.skipif(
    os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
    reason='requires explicitly enabled isolated PostgreSQL',
)


def make_tenant():
    with SessionLocal.begin() as db:
        tenant = Tenant(name='fault test')
        db.add(tenant)
    return tenant.id


def test_page_rollback_then_concurrent_resume():
    tenant = make_tenant()
    assert checkpoint(tenant) == 1
    event = Event(ndr_id='event', awb='shipment', brand='brand', reason_code='test',
                  attempt_no=1, attempted_at=datetime.now(timezone.utc))
    page = Page(data=[event], page=1, per_page=50, total=2, next_page=2)
    invalid = page.model_copy(update={'data': [
        event, event.model_copy(update={'ndr_id': 'x' * 121}),
    ]})
    from sqlalchemy.exc import DataError
    with pytest.raises((DataError, IntegrityError)):
        persist_page(tenant, invalid, 1)
    assert checkpoint(tenant) == 1
    with SessionLocal() as db:
        assert db.scalar(text('SELECT count(*) FROM shipments WHERE tenant_id=:t'), {'t': tenant}) == 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: persist_page(tenant, page, 1), range(2)))
    assert results.count(1) == results.count(None) == 1
    assert checkpoint(tenant) == 2
    replay = page.model_copy(update={'page': 2, 'next_page': None})
    assert persist_page(tenant, replay, 2) == 0
    with SessionLocal() as db:
        assert db.scalar(text('SELECT count(*) FROM jobs WHERE tenant_id=:t'), {'t': tenant}) == 1
        assert db.scalar(text('SELECT duplicates FROM tms_health WHERE tenant_id=:t'), {'t': tenant}) == 1


def test_concurrent_write_loss_then_read_only_recovery():
    tenant = make_tenant()
    operation = uuid4()
    attempt = Attempt(date=date.today(), slot='morning')
    with SessionLocal.begin() as db:
        db.add(Shipment(tenant_id=tenant, awb='synthetic'))

    class Courier:
        writes = 0

        async def reattempt(self, *_):
            self.writes += 1
            raise UncertainWrite('transport')

        async def get_shipment(self, awb):
            return ShipmentState(awb=awb, status='open', next_attempt=attempt)

    courier = Courier()

    async def run():
        async def submit():
            return await submit_reattempt(courier, tenant, 'synthetic', attempt, operation)
        assert await asyncio.gather(submit(), submit()) == ['uncertain', 'uncertain']
        assert await reconcile_reattempt(courier, tenant, operation) == 'observed_match'

    asyncio.run(run())
    assert courier.writes == 1
