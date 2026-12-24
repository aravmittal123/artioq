"""PostgreSQL request accounting and transactional page ingestion."""
import asyncio
import hashlib
import hmac
from datetime import timedelta

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from app.db import SessionLocal
from app.config import settings
from app.models import Brand, Job, NDREvent, Shipment, Tenant, now
from app.tms import Gateway, TMSError
from app.tms_health import RequestMetrics, record_health


async def sync_configured_tenant(max_pages: int = 10) -> dict:
    config = settings()
    if not config.tms_tenant_id:
        raise TMSError('missing_local_tenant')
    key = config.tms_api_key.get_secret_value()
    await asyncio.to_thread(checkpoint, config.tms_tenant_id)
    metrics = RequestMetrics()
    success = False
    try:
        async with Gateway(key, PostgresBudget(key, config.app_secret_key), observe=metrics.observe) as gateway:
            result = await sync(gateway, config.tms_tenant_id, max_pages)
        success = True
        return result
    finally:
        await asyncio.to_thread(record_health, config.tms_tenant_id, success=success, **metrics.counts)


class PostgresBudget:
    def __init__(self, api_key: str, fingerprint_secret: str):
        self.scope = hmac.new(fingerprint_secret.encode(), api_key.encode(), hashlib.sha256).hexdigest()

    def _update(self, limit: int, cooldown: float | None = None) -> float:
        params = {'scope': self.scope}
        with SessionLocal.begin() as db:
            db.execute(text('INSERT INTO tms_quota(scope) VALUES (:scope) ON CONFLICT DO NOTHING'), params)
            db.execute(text('SELECT scope FROM tms_quota WHERE scope=:scope FOR UPDATE'), params)
            timestamp = db.scalar(text('SELECT clock_timestamp()'))
            if cooldown is not None:
                db.execute(text('UPDATE tms_quota SET cooldown=greatest(cooldown,:until) WHERE scope=:scope'),
                           {**params, 'until': timestamp + timedelta(seconds=cooldown)})
                return 0
            wait = db.scalar(text("""SELECT CASE WHEN cooldown > :ts THEN extract(epoch FROM cooldown - :ts) ELSE 0 END
                FROM tms_quota WHERE scope=:scope"""), {**params, 'ts': timestamp})
            if wait:
                return float(wait)
            cutoff = timestamp - timedelta(seconds=60)
            db.execute(text('DELETE FROM tms_reservations WHERE scope=:scope AND reserved_at <= :cutoff'),
                       {**params, 'cutoff': cutoff})
            reservations = db.scalars(text(
                'SELECT reserved_at FROM tms_reservations WHERE scope=:scope ORDER BY reserved_at'), params).all()
            if len(reservations) >= limit:
                return (reservations[len(reservations) - limit] - cutoff).total_seconds()
            db.execute(text('INSERT INTO tms_reservations VALUES (:scope,:ts)'), {**params, 'ts': timestamp})
            return 0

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
    params = {'tenant': tenant_id}
    with SessionLocal.begin() as db:
        current = db.scalar(text('SELECT next_page FROM tms_checkpoints WHERE tenant_id=:tenant FOR UPDATE'), params)
        if current != expected_page:
            return None
        created = 0
        for event in page.data:
            brand = db.scalar(select(Brand).where(Brand.tenant_id == tenant_id, Brand.name == event.brand))
            if brand is None:
                brand = Brand(tenant_id=tenant_id, name=event.brand)
                db.add(brand)
                db.flush()
            shipment = db.scalar(insert(Shipment).values(
                tenant_id=tenant_id, awb=event.awb, brand_id=brand.id, payment_mode=event.payment_mode,
                preferred_language=event.preferred_language,
            ).on_conflict_do_nothing(index_elements=['tenant_id', 'awb']).returning(Shipment.id))
            if shipment is None:
                shipment = db.scalar(select(Shipment.id).where(
                    Shipment.tenant_id == tenant_id, Shipment.awb == event.awb))
            event_id = db.scalar(insert(NDREvent).values(
                tenant_id=tenant_id, shipment_id=shipment, external_event_id=event.ndr_id,
                reason=event.reason_code, attempt=event.attempt_no, occurred_at=event.attempted_at,
            ).on_conflict_do_nothing(index_elements=['tenant_id', 'external_event_id']).returning(NDREvent.id))
            if event_id:
                db.add(Job(tenant_id=tenant_id, kind='ndr_recovery', idempotency_key=event_id,
                           payload={'event_id': event_id}, due_at=now(), status='deferred'))
                created += 1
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


async def sync(gateway, tenant_id: str, max_pages: int = 10) -> dict:
    page_number = await asyncio.to_thread(checkpoint, tenant_id)
    count = pages = 0
    for _ in range(max_pages):
        page = await gateway.list_events(page_number)
        created = await asyncio.to_thread(persist_page, tenant_id, page, page_number)
        if created is None:
            break
        count += created
        pages += 1
        if page.next_page is None:
            break
        page_number = page.next_page
    return {'pages': pages, 'new_events': count}
