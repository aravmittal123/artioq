"""Transport for the verified Dellivery sandbox contract."""
import asyncio
import hashlib
import logging
import random
import time
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import quote

import httpx
from pydantic import AwareDatetime, BaseModel, Field, ValidationError, model_validator

from app.config import settings

BASE = 'https://d2fx6o52qv8n2b.cloudfront.net'
# The competition brief names a second sandbox address. Each address accepts only the keys it issued.
OTHER_BASE = 'https://em6eedf3kv.ap-south-1.awsapprunner.com'
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpcore').setLevel(logging.WARNING)


class TMSError(Exception):
    def __init__(self, category: str, status: int | None = None):
        self.category = category
        self.status = status
        super().__init__(category)


class UncertainWrite(TMSError):
    pass


class Event(BaseModel):
    ndr_id: str = Field(min_length=1, max_length=120)
    awb: str = Field(pattern=r'^[A-Za-z0-9_-]{1,100}$')
    brand: str = Field(min_length=1, max_length=120)
    reason_code: str = Field(min_length=1, max_length=80)
    attempt_no: int = Field(strict=True, ge=1)
    attempted_at: AwareDatetime
    payment_mode: str | None = Field(default=None, max_length=20)
    preferred_language: str | None = None

    @model_validator(mode='before')
    @classmethod
    def keep_language_only(cls, value):
        """Take the preferred language and drop the customer's name and phone number."""
        if not isinstance(value, dict):
            return value
        customer = value.get('customer')
        language = customer.get('preferred_language') if isinstance(customer, dict) else None
        return {**{key: item for key, item in value.items() if key != 'customer'},
                'preferred_language': language if language in ('en', 'hi', 'hinglish', 'ta') else None}


class Page(BaseModel):
    data: list[Event] = Field(max_length=50)
    page: int = Field(strict=True, ge=1)
    per_page: int = Field(strict=True, ge=1, le=50)
    total: int = Field(strict=True, ge=0)
    next_page: int | None


class Attempt(BaseModel):
    date: date
    slot: Literal['morning', 'afternoon', 'evening']


class ShipmentState(BaseModel):
    awb: str
    status: str
    next_attempt: Attempt | None
    opted_out: bool = False
    address: dict[str, str | None] | None = None
    payment_mode: str | None = None
    payment_link: str | None = None


class Serviceability(BaseModel):
    pincode: str = Field(pattern=r'^[1-9][0-9]{5}$')
    valid: bool = Field(strict=True)
    serviceable: bool = Field(strict=True)


class SandboxEvent(BaseModel):
    awb: str = Field(pattern=r'^[A-Za-z0-9_-]{1,100}$')

    @model_validator(mode='before')
    @classmethod
    def unwrap(cls, value):
        return value['data'] if isinstance(value, dict) and isinstance(value.get('data'), dict) else value


def retry_after(value: str | None) -> float:
    if value and value.isascii() and value.isdecimal() and len(value) <= 12:
        return float(value)
    if value:
        try:
            return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            pass
    return 60


# Hashes of keys that OTHER_BASE accepted, so later requests start there. Losing it costs one extra request.
other_keys: set[str] = set()


class Gateway:
    def __init__(self, api_key, budget, *, transport=None, deadline=25, jitter=random.uniform, observe=None):
        if not api_key:
            raise TMSError('missing_credentials')
        self.budget = budget
        self.deadline = deadline
        self.jitter = jitter
        self.observe = observe
        self.key_id = hashlib.sha256(api_key.encode()).hexdigest()
        self.client = httpx.AsyncClient(
            base_url=OTHER_BASE if self.key_id in other_keys else BASE, headers={'Authorization': f'Bearer {api_key}'},
            follow_redirects=False, trust_env=False, transport=transport,
            timeout=httpx.Timeout(connect=4, read=7, write=5, pool=3),
            limits=httpx.Limits(max_connections=8, max_keepalive_connections=4),
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.client.aclose()

    async def _request(self, method, path, schema, **options):
        """Send a request. If the address does not know the key, send it once to the other address."""
        until = time.monotonic() + self.deadline
        try:
            return await self._send(method, path, schema, until=until, **options)
        except UncertainWrite:
            raise
        except TMSError as error:
            # 401 means nothing was read or changed, so even a write can go to the other address.
            if error.category != 'authentication':
                raise
        first = self.client.base_url
        self.client.base_url = BASE if first.host == httpx.URL(OTHER_BASE).host else OTHER_BASE
        try:
            result = await self._send(method, path, schema, until=until, **options)
        except TMSError as error:
            if error.category == 'authentication':
                self.client.base_url = first
            raise
        if self.client.base_url.host == httpx.URL(OTHER_BASE).host:
            if len(other_keys) >= 10_000:
                other_keys.clear()
            other_keys.add(self.key_id)
        else:
            other_keys.discard(self.key_id)
        return result

    async def _send(self, method, path, schema, *, until, bulk=False, before_dispatch=None, **kwargs):
        writing = method == 'POST'
        dispatched = uncertain = False
        attempts = 4 if not writing or settings().tms_retry_writes else 1
        try:
            async with asyncio.timeout(until - time.monotonic()):
                for number in range(attempts):
                    await self.budget.acquire(bulk=bulk)
                    if before_dispatch is not None:
                        await before_dispatch()
                    dispatched = True
                    started = time.monotonic()
                    status = None
                    try:
                        async with self.client.stream(method, path, **kwargs) as response:
                            status = response.status_code
                            if status == 429:
                                await self.budget.cooldown(retry_after(response.headers.get('Retry-After')))
                            if status in (429, 500, 502, 503, 504):
                                error = TMSError('rate_limited' if status == 429 else 'transient', status)
                            elif not response.is_success:
                                kind = {401: 'authentication', 403: 'authorization', 404: 'not_found',
                                        400: 'validation', 422: 'validation'}.get(status, 'unexpected_status')
                                raise TMSError(kind, status)
                            else:
                                if response.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                                    raise TMSError('invalid_content_type')
                                body = bytearray()
                                async for chunk in response.aiter_bytes(chunk_size=65536):
                                    body.extend(chunk)
                                    if len(body) > 2_000_000:
                                        raise TMSError('oversized_response')
                                return schema.model_validate_json(bytes(body))
                    except httpx.TransportError:
                        error = TMSError('transport')
                    finally:
                        if self.observe:
                            self.observe(status, round((time.monotonic() - started) * 1000), number > 0)
                    # Retries reuse the same Idempotency-Key. One unclear attempt keeps the result unclear.
                    uncertain = uncertain or error.category != 'rate_limited'
                    if number == attempts - 1:
                        raise error
                    await asyncio.sleep(self.jitter(0, min(8, 2**number)))
        except (TimeoutError, ValidationError, TMSError) as exc:
            error = exc if isinstance(exc, TMSError) else TMSError(
                'deadline' if isinstance(exc, TimeoutError) else 'invalid_schema')
            if writing and dispatched and (uncertain or error.category not in {
                'authentication', 'authorization', 'not_found', 'validation', 'rate_limited',
            }):
                raise UncertainWrite(error.category, error.status) from None
            raise error from None

    async def list_events(self, page: int = 1) -> Page:
        result = await self._request('GET', '/v1/ndr', Page, bulk=True,
                                     params={'status': 'open', 'page': page, 'per_page': 50})
        if result.page != page or result.per_page != 50 or (
            result.next_page is not None and result.next_page != page + 1
        ):
            raise TMSError('invalid_pagination')
        return result

    async def find_open_events(self, awb: str) -> list[Event]:
        result = await self._request('GET', '/v1/ndr', Page,
                                     params={'status': 'open', 'page': 1, 'per_page': 50, 'awb': awb})
        if result.page != 1 or result.next_page is not None or any(event.awb != awb for event in result.data):
            raise TMSError('invalid_pagination')
        return result.data

    async def get_shipment(self, awb: str) -> ShipmentState:
        if not awb or awb in {'.', '..'}:
            raise TMSError('validation')
        result = await self._request('GET', '/v1/shipments/' + quote(awb, safe=''), ShipmentState)
        if result.awb != awb:
            raise TMSError('shipment_mismatch')
        return result

    async def reattempt(self, awb: str, attempt: Attempt, operation_key: str, *,
                        before_dispatch=None) -> ShipmentState:
        if not awb or awb in {'.', '..'} or not operation_key:
            raise TMSError('validation')
        return await self._request(
            'POST', '/v1/shipments/' + quote(awb, safe='') + '/reattempt', ShipmentState,
            headers={'Idempotency-Key': operation_key},
            json={**attempt.model_dump(mode='json'), 'note': 'Artioq confirmed reattempt'},
            before_dispatch=before_dispatch,
        )

    async def check_serviceability(self, pincode: str) -> Serviceability:
        if len(pincode) != 6 or not pincode.isascii() or not pincode.isdigit() or pincode[0] == '0':
            raise TMSError('validation')
        result = await self._request('GET', '/v1/pincodes/' + pincode, Serviceability)
        if result.pincode != pincode or (result.serviceable and not result.valid):
            raise TMSError('malformed_response')
        return result

    async def serviceable(self, pincode: str) -> bool:
        result = await self.check_serviceability(pincode)
        return result.valid and result.serviceable

    async def update_shipment(self, awb: str, action: Literal['address', 'payment-mode', 'rto'],
                              payload: dict, operation_key: str, *, before_dispatch=None) -> ShipmentState:
        if action not in {'address', 'payment-mode', 'rto'} or not awb or awb in {'.', '..'}:
            raise TMSError('validation')
        return await self._request(
            'POST', '/v1/shipments/' + quote(awb, safe='') + '/' + action, ShipmentState,
            json=payload, headers={'Idempotency-Key': operation_key},
            before_dispatch=before_dispatch,
        )

    async def create_sandbox_event(self, reason: str, language: str) -> str:
        """Create a disposable test parcel with one failed delivery. Dellivery offers this only in its sandbox."""
        result = await self._request('POST', '/v1/sandbox/ndr', SandboxEvent, json={
            'reason_code': reason, 'language': language, 'customer_name': 'Synthetic Test'})
        return result.awb

    async def opt_out(self, awb: str, operation_key: str, *, before_dispatch=None) -> ShipmentState:
        if not awb or awb in {'.', '..'} or not operation_key:
            raise TMSError('validation')
        return await self._request(
            'POST', '/v1/shipments/' + quote(awb, safe='') + '/opt-out', ShipmentState,
            json={}, headers={'Idempotency-Key': operation_key}, before_dispatch=before_dispatch,
        )
