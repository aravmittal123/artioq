"""A simulated courier for guest workspaces.

It answers the same HTTP requests as Dellivery, so the real client, retries, idempotency keys and checks all run.
It has no network code. A guest credential is a separate type, so a supplied key can never select this courier
and a guest can never reach the real one.
"""
import asyncio
import json
from dataclasses import dataclass

import httpx
from sqlalchemy import select

from app.db import SessionLocal
from app.models import DemoCourierShipment, DemoWorkspace
from app.tms import Gateway

UNSERVICEABLE_PIN = '744301'
# Parcels whose customer was also simulated. Only a guest workspace has a simulated courier, so no other parcel can match.
PLAYED_PREFIX = 'TRYS'
PLAYED = f"""EXISTS (SELECT 1 FROM demo_courier played WHERE played.tenant_id = {{shipment}}.tenant_id
    AND played.awb = {{shipment}}.awb AND played.awb LIKE '{PLAYED_PREFIX}%')"""

# Parcels made to try the Telegram bot. The chat is genuine, but the customer is an approved tester.
TELEGRAM_TEST = 'EXISTS (SELECT 1 FROM telegram_links tested WHERE tested.shipment_id = {shipment}.id)'
# Parcels an administrator made to try the web chat. The event is written with the link, so no parcel is ever unmarked.
WEB_TEST_EVENT = 'web_test_created'
WEB_TEST = f"{{shipment}}.id IN (SELECT shipment_id FROM timeline_events WHERE event_type = '{WEB_TEST_EVENT}')"
# None of these may reach an operational number.
NOT_OPERATIONAL = f'({PLAYED} OR {TELEGRAM_TEST} OR {WEB_TEST})'


@dataclass(frozen=True)
class DemoKey:
    tenant_id: str
    recovered: bool = False  # The simulated outage has ended, so reads work again.


def is_demo(db, tenant_id):
    return db.scalar(select(DemoWorkspace.tenant_id).where(DemoWorkspace.tenant_id == tenant_id)) is not None


class NoBudget:
    """The simulated courier has no shared request allowance to protect."""

    async def acquire(self, *, bulk):
        return None

    async def cooldown(self, seconds):
        return None


def _apply(state, action, body):
    if action == 'reattempt':
        return {**state, 'next_attempt': {'date': body['date'], 'slot': body['slot']}}
    if action == 'address':
        return {**state, 'address': body}
    if action == 'payment-mode':
        return {**state, 'payment_mode': 'PREPAID_PENDING',
                'payment_link': f'https://pay.example.invalid/demo/{state["awb"]}'}
    if action == 'rto':
        return {**state, 'status': 'RTO_CONFIRMED'}
    if action == 'opt-out':
        return {**state, 'opted_out': True}
    raise ValueError(action)


class DemoTransport(httpx.AsyncBaseTransport):
    def __init__(self, key: DemoKey):
        self.key = key

    def _answer(self, method, path, operation_key, body):
        """Return a status and body, or None when the response is lost."""
        parts = path.strip('/').split('/')
        if parts[:2] == ['v1', 'pincodes'] and len(parts) == 3:
            return 200, {'pincode': parts[2], 'valid': True, 'serviceable': parts[2] != UNSERVICEABLE_PIN}
        if parts[:2] != ['v1', 'shipments'] or len(parts) not in (3, 4):
            return 404, {}
        with SessionLocal.begin() as db:
            row = db.scalar(select(DemoCourierShipment).where(
                DemoCourierShipment.tenant_id == self.key.tenant_id, DemoCourierShipment.awb == parts[2],
            ).with_for_update())
            if row is None:
                return 404, {}
            if row.fault == 'reads_down':
                if not self.key.recovered:
                    return None
                row.fault = None
            if method == 'GET':
                return 200, row.state
            if operation_key in row.operation_keys:
                return 200, row.state  # Deduplicated by the idempotency key.
            row.state = _apply(row.state, parts[3], body)
            row.operation_keys = [*row.operation_keys, operation_key]
            row.writes += 1
            if row.fault == 'lost_response':
                row.fault = 'reads_down'  # The change is saved, but nothing the courier says gets back.
                return None
            return 200, row.state

    async def handle_async_request(self, request):
        body = json.loads(await request.aread() or b'null')
        answer = await asyncio.to_thread(self._answer, request.method, request.url.path,
                                         request.headers.get('Idempotency-Key'), body)
        if answer is None:
            raise httpx.ReadTimeout('Simulated lost response', request=request)
        return httpx.Response(answer[0], json=answer[1], request=request)


def demo_gateway(key: DemoKey) -> Gateway:
    return Gateway('simulated-courier', NoBudget(), transport=DemoTransport(key), jitter=lambda *_: 0)
