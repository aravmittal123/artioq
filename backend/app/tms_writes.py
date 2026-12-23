"""Persist intent before dispatch and reconcile with read-only requests."""
import asyncio
from uuid import UUID

from sqlalchemy import text

from app.db import SessionLocal
from app.tms import Attempt, Gateway, TMSError, UncertainWrite


def _reserve(operation_id, tenant_id, awb, attempt):
    params = dict(operation=operation_id, tenant=tenant_id, awb=awb,
                  date=attempt.date, slot=attempt.slot)
    with SessionLocal.begin() as db:
        created = db.scalar(text("""
            INSERT INTO tms_reattempts(operation_id, tenant_id, awb, attempt_date, slot, status)
            VALUES (:operation, :tenant, :awb, :date, :slot, 'uncertain')
            ON CONFLICT DO NOTHING RETURNING operation_id
        """), params)
        row = db.execute(text("""
            SELECT awb, attempt_date, slot, status FROM tms_reattempts
            WHERE operation_id=:operation AND tenant_id=:tenant
        """), params).one_or_none()
        if row is None or (row.awb, row.attempt_date, row.slot) != (awb, attempt.date, attempt.slot):
            raise TMSError('operation_conflict')
        return bool(created), row.status


def _finish(operation_id, tenant_id, status):
    with SessionLocal.begin() as db:
        current = db.scalar(text("""
            UPDATE tms_reattempts SET status=:status, updated_at=clock_timestamp()
            WHERE operation_id=:operation AND tenant_id=:tenant AND status='uncertain'
            RETURNING status
        """), dict(operation=operation_id, tenant=tenant_id, status=status))
        if current is not None:
            return current
        return db.scalar(text("""
            SELECT status FROM tms_reattempts WHERE operation_id=:operation AND tenant_id=:tenant
        """), dict(operation=operation_id, tenant=tenant_id))


async def submit_reattempt(gateway: Gateway, tenant_id: str, awb: str,
                           attempt: Attempt, operation_id: UUID) -> str:
    """Call from a trusted service after authorizing the tenant and shipment."""
    created, status = await asyncio.to_thread(_reserve, operation_id, tenant_id, awb, attempt)
    if not created:
        return status
    try:
        reply = await gateway.reattempt(awb, attempt, str(operation_id))
    except UncertainWrite:
        return 'uncertain'
    except TMSError:
        return await asyncio.to_thread(_finish, operation_id, tenant_id, 'rejected')
    if reply.awb == awb and reply.next_attempt == attempt:
        return await asyncio.to_thread(_finish, operation_id, tenant_id, 'verified')
    return 'uncertain'


def _load(operation_id, tenant_id):
    with SessionLocal() as db:
        return db.execute(text("""
            SELECT awb, attempt_date, slot, status FROM tms_reattempts
            WHERE operation_id=:operation AND tenant_id=:tenant
        """), dict(operation=operation_id, tenant=tenant_id)).one_or_none()


async def reconcile_reattempt(gateway: Gateway, tenant_id: str, operation_id: UUID) -> str:
    row = await asyncio.to_thread(_load, operation_id, tenant_id)
    if row is None:
        raise TMSError('operation_not_found')
    if row.status != 'uncertain':
        return row.status
    shipment = await gateway.get_shipment(row.awb)
    if shipment.next_attempt == Attempt(date=row.attempt_date, slot=row.slot):
        return await asyncio.to_thread(_finish, operation_id, tenant_id, 'observed_match')
    return 'uncertain'
