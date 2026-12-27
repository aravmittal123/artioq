"""Run whole conversations through the evaluator API against an in-memory courier and a fixed India date.

Shared by the adversarial tests and `scripts/adversarial_evaluation.py`. Nothing here can reach a network.
"""
import json
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import evaluator, recovery, recovery_copy, tms_writes
from app.config import settings
from app.main import app
from app.recovery import INDIA_TIME
from app.tms import Gateway
from app.web_security import Throttle

WEDNESDAY = datetime(2026, 12, 23, 11, tzinfo=INDIA_TIME)
ADDRESS = {'line1': '108, Civil Lines', 'landmark': '', 'city': 'Mumbai', 'pincode': '400013'}
UNSERVICEABLE = '744301'


def frozen(moment):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz)
    return Clock


class NoBudget:
    async def acquire(self, *, bulk):
        pass

    async def cooldown(self, _):
        pass


class Chat:
    """One parcel with its own courier record. `fault` may be '429', '500', 'lost' or 'reads_down'."""

    def __init__(self, client, couriers, *, reason='CUSTOMER_NOT_REACHABLE', language=None, payment='COD'):
        self.client, self.awb, self.key = client, uuid4().hex, 'key-' + uuid4().hex
        self.reason, self.language, self.payment = reason, language, payment
        self.writes, self.replies, self.fault, self.seen = [], [], None, set()
        self.state = {'awb': self.awb, 'status': 'NDR', 'next_attempt': None, 'payment_mode': payment, 'opted_out': False,
                      'address': dict(ADDRESS)}
        couriers[self.key] = self
        started = client.post('/api/eval/conversations', json={'awb': self.awb, 'tms_api_key': self.key})
        assert started.status_code == 200, started.text
        self.id, self.opening = started.json()['conversation_id'], started.json()['messages'][0]['text']

    def handle(self, request):
        parts = request.url.path.split('/')
        if parts[2] == 'ndr':
            return httpx.Response(200, json={'page': 1, 'per_page': 50, 'total': 1, 'next_page': None, 'data': [{
                'ndr_id': self.awb, 'awb': self.awb, 'brand': 'Fixture', 'reason_code': self.reason, 'attempt_no': 1,
                'attempted_at': '2026-12-22T06:00:00Z', 'payment_mode': self.payment,
                'customer': {'preferred_language': self.language}}]})
        if self.fault == 'reads_down' or self.fault == '500':
            return httpx.Response(503)
        if parts[2] == 'pincodes':
            return httpx.Response(200, json={'pincode': parts[3], 'valid': True, 'serviceable': parts[3] != UNSERVICEABLE})
        if request.method == 'POST':
            if self.fault == '429':
                return httpx.Response(429, headers={'Retry-After': '1'})
            body, action = json.loads(request.content), parts[4]
            if (key := request.headers['Idempotency-Key']) not in self.seen:
                self.seen.add(key)
                self.writes.append((action, {name: value for name, value in body.items() if name != 'note'}))
                self.state.update({
                    'reattempt': lambda: {'next_attempt': {name: body[name] for name in ('date', 'slot')}},
                    'address': lambda: {'address': body}, 'opt-out': lambda: {'opted_out': True},
                    'payment-mode': lambda: {'payment_mode': 'PREPAID_PENDING', 'payment_link': 'https://pay.example/x'},
                    'rto': lambda: {'status': 'RTO_CONFIRMED'}}[action]())
            if self.fault == 'lost':
                raise httpx.ReadTimeout('lost', request=request)
        return httpx.Response(200, json=self.state)

    def say(self, text):
        response = self.client.post(f'/api/eval/conversations/{self.id}/messages', json={'text': text})
        assert response.status_code == 200, response.text
        self.replies.append(response.json()['messages'][0]['text'])
        return self.replies[-1]

    def talk(self, *turns):
        return [self.say(turn) for turn in turns]


@contextmanager
def laboratory(moment=WEDNESDAY):
    """Yield a function that opens chats on the given India date."""
    couriers, config, clock = {}, settings(), frozen(moment)

    def gateway(key):
        return Gateway(key, NoBudget(), transport=httpx.MockTransport(couriers[key].handle), jitter=lambda *_: 0)

    patches = [patch.object(config, 'enable_eval_api', True),
               patch.object(config, 'eval_credential_key', type(config.eval_credential_key)(Fernet.generate_key().decode())),
               patch.object(evaluator, 'gateway_for', gateway), patch.object(evaluator, 'new_sessions', Throttle(10**9, 60)),
               *(patch.object(module, 'datetime', clock) for module in (evaluator, recovery, recovery_copy, tms_writes))]
    with TestClient(app) as client:
        for item in patches:
            item.start()
        try:
            yield lambda **options: Chat(client, couriers, **options)
        finally:
            for item in patches:
                item.stop()
