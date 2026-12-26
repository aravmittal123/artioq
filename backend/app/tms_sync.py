"""PostgreSQL request accounting and transactional page ingestion."""
import asyncio
import hashlib
import hmac
import time

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.db import SessionLocal
from app.config import settings
from app.models import Brand, Job, NDREvent, Shipment, Tenant, now, uid
from app.tms import Gateway, TMSError
from app.tms_health import RequestMetrics, record_health


async def sync_configured_tenant(max_pages: int = 10, seconds: float | None = None) -> dict:
    config = settings()
    if not config.tms_tenant_id:
        raise TMSError('missing_local_tenant')
    key = config.tms_api_key.get_secret_value()
    await asyncio.to_thread(checkpoint, config.tms_tenant_id)
    metrics = RequestMetrics()
    success = False
    try:
        async with Gateway(key, PostgresBudget(key, config.app_secret_key), observe=metrics.observe) as gateway:
            result = await sync(gateway, config.tms_tenant_id, max_pages, seconds)
        success = True
        return result
    finally:
        await asyncio.to_thread(record_health, config.tms_tenant_id, success=success, **metrics.counts)


class PostgresBudget:
    def __init__(self, api_key: str, fingerprint_secret: str):
        self.scope = hmac.new(fingerprint_secret.encode(), api_key.encode(), hashlib.sha256).hexdigest()

    def _update(self, limit: int, cooldown: float | None = None) -> float:
        """Reserve one request, or return the seconds to wait. One round trip, because the database can be far away."""
        with SessionLocal.begin() as db:
            return float(db.scalar(text('SELECT tms_reserve(:scope, :limit, CAST(:cooldown AS double precision))'),
                                   {'scope': self.scope, 'limit': limit, 'cooldown': cooldown}))

    async def acquire(self, *, bulk: bool):
        while wait := await asyncio.to_thread(self._update, 25 if bulk else 30):
            await asyncio.sleep(wait)

    async def cooldown(self, seconds: float):
        await asyncio.to_thread(self._update, 30, seconds)


def checkpoint(tenant_id: str) -> int:
    with SessionLocal.begin() as db:
        if db.get(Tenant, tenant_id) is None:
            raise TMSError('unknown_local_tenant')
        db.execute(text('INSERT INTO tms_checkpoints(tenant_id) VALUES (:tenant) ON CONFLICT DO NOTHING'),
                   {'tenant': tenant_id})
        return db.scalar(text('SELECT next_page FROM tms_checkpoints WHERE tenant_id=:tenant'),
                         {'tenant': tenant_id})


def persist_page(tenant_id, page, expected_page):
    """Save one page. `expected_page` is the checkpoint to move on, or None to leave it where it is."""
    params = {'tenant': tenant_id}
    with SessionLocal.begin() as db:
        current = db.scalar(text('SELECT next_page FROM tms_checkpoints WHERE tenant_id=:tenant FOR UPDATE'), params)
        if expected_page is not None and current != expected_page:
            return None
        # One statement for each table. A statement for each record took longer than a scheduler visit on a distant database.
        names = {event.brand for event in page.data}
        brands = dict(db.execute(select(Brand.name, Brand.id).where(
            Brand.tenant_id == tenant_id, Brand.name.in_(names))).all())
        for name in sorted(names - brands.keys()):
            brands[name] = uid()
            db.add(Brand(id=brands[name], tenant_id=tenant_id, name=name))
        db.flush()
        shipments, created = {}, 0
        if page.data:
            db.execute(insert(Shipment).values([dict(
                id=uid(), tenant_id=tenant_id, awb=event.awb, brand_id=brands[event.brand], status='unknown',
                payment_mode=event.payment_mode, preferred_language=event.preferred_language,
            ) for event in page.data]).on_conflict_do_nothing(index_elements=['tenant_id', 'awb']))
            shipments = dict(db.execute(select(Shipment.awb, Shipment.id).where(
                Shipment.tenant_id == tenant_id, Shipment.awb.in_({event.awb for event in page.data}))).all())
            event_ids = db.scalars(insert(NDREvent).values([dict(
                id=uid(), tenant_id=tenant_id, shipment_id=shipments[event.awb], external_event_id=event.ndr_id,
                reason=event.reason_code, attempt=event.attempt_no, occurred_at=event.attempted_at,
            ) for event in page.data]).on_conflict_do_nothing(
                index_elements=['tenant_id', 'external_event_id']).returning(NDREvent.id)).all()
            db.add_all(Job(tenant_id=tenant_id, kind='ndr_recovery', idempotency_key=event_id,
                           payload={'event_id': event_id}, due_at=now(), status='deferred') for event_id in event_ids)
            created = len(event_ids)
        if expected_page is not None:
            db.execute(text("""UPDATE tms_checkpoints SET next_page=:next,
                last_success=CASE WHEN :complete THEN clock_timestamp() ELSE last_success END
                WHERE tenant_id=:tenant"""),
                {**params, 'next': page.next_page or 1, 'complete': page.next_page is None})
        duplicates = len(page.data) - created
        if duplicates:
            db.execute(text("""INSERT INTO tms_health(tenant_id,duplicates) VALUES (:tenant,:duplicates)
                ON CONFLICT (tenant_id) DO UPDATE SET duplicates=tms_health.duplicates+excluded.duplicates
            """), {**params, 'duplicates': duplicates})
        return created


async def sync(gateway, tenant_id: str, max_pages: int = 10, seconds: float | None = None) -> dict:
    """Stop between pages once `seconds` have passed, so a slow visit ends as saved progress and not as a failure."""
    started = time.monotonic()
    page_number = await asyncio.to_thread(checkpoint, tenant_id)
    count = pages = 0
    for _ in range(max_pages):
        if pages and seconds and time.monotonic() - started >= seconds:
            break
        page = await gateway.list_events(page_number)
        created = await asyncio.to_thread(persist_page, tenant_id, page, page_number)
        if created is None:
            break
        count += created
        pages += 1
        if page.next_page is None:
            break
        page_number = page.next_page
        if pages == 1 and (newest := -(-page.total // page.per_page)) > page.page:
            # Dellivery adds new failures to the end of the list. Reading it on each visit finds them long before the scan does.
            count += await asyncio.to_thread(persist_page, tenant_id, await gateway.list_events(newest), None)
    return {'pages': pages, 'new_events': count}
