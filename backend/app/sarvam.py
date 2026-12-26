"""Transport for the documented Sarvam Voice Agents (Samvaad) contract. See docs/SARVAM_INTEGRATION.md."""
import asyncio
import json
import logging
import re
from datetime import datetime
from decimal import Decimal
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from app.tms import retry_after

BASE = 'https://apps.sarvam.ai/api'
CALL_REFERENCE = 'artioq_call_ref'
INDIAN_MOBILE = re.compile(r'\+91[6-9][0-9]{9}')
LANGUAGE_NAMES = {'en': 'English', 'hi': 'Hindi', 'hinglish': 'Hindi', 'ta': 'Tamil'}
MAX_READ_WAIT = 5
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('httpcore').setLevel(logging.WARNING)


class SarvamError(Exception):
    def __init__(self, category: str, status: int | None = None, retry_after: float | None = None):
        self.category = category
        self.status = status
        self.retry_after = retry_after
        super().__init__(category)


class UncertainCall(SarvamError):
    """The provider may have accepted the call. Never dial again on this evidence."""


class OutboundCall(BaseModel):
    user_phone_number: str = Field(repr=False)
    variables: dict[str, str] = Field(repr=False)
    webhook_url: str
    webhook_metadata: dict[str, str] = Field(repr=False)
    language: str | None = None

    @field_validator('user_phone_number')
    @classmethod
    def indian_mobile(cls, value):
        if not INDIAN_MOBILE.fullmatch(value):
            raise ValueError('An Indian mobile number in E.164 form is required')
        return value

    @field_validator('webhook_url')
    @classmethod
    def secure_callback(cls, value):
        if not value.startswith('https://'):
            raise ValueError('An HTTPS callback is required')
        return value


class Created(BaseModel):
    attempt_id: str = Field(min_length=1, max_length=120)


class CallAttempt(BaseModel):
    """Only the fields Artioq needs. The unmasked user_contact is dropped while parsing."""
    attempt_id: str = Field(min_length=1, max_length=120)
    interaction_id: str | None = None
    connectivity_status: str | None = None
    ended_by: str | None = None
    duration_in_seconds: Decimal | None = Field(default=None, ge=0)
    end_datetime: datetime | None = None
    language_name: str | None = None

    @property
    def duration_ms(self):
        return None if self.duration_in_seconds is None else int((self.duration_in_seconds * 1000).to_integral_value())


class AttemptPage(BaseModel):
    items: list[CallAttempt] = Field(max_length=1000)
    total: int = Field(ge=0)


def status_for(attempt: CallAttempt) -> str | None:
    """Map documented terminal evidence. Anything else stays unresolved."""
    if attempt.connectivity_status == 'connected':
        finished = attempt.end_datetime is not None and attempt.duration_in_seconds is not None
        return 'completed' if finished else None
    return attempt.connectivity_status if attempt.connectivity_status in {'no_answer', 'busy', 'failed'} else None


class SarvamVoice:
    def __init__(self, api_key, *, org_id, workspace_id, app_id, app_version, connection_id,
                 agent_phone_number, transport=None, sleep=asyncio.sleep):
        if not all((api_key, org_id, workspace_id, app_id, app_version, connection_id, agent_phone_number)):
            raise SarvamError('missing_configuration')
        scope = [quote(value, safe='') for value in (org_id, workspace_id, app_id)]
        self.create_path = '/outbounds/v1/orgs/{}/workspaces/{}/outbounds'.format(*scope[:2])
        self.attempts_path = '/analytics/v1/{}/{}/{}/attempts'.format(*scope)
        self.agent = {'app_id': app_id, 'app_version': app_version, 'app_type': 'agent',
                      'connection_config': {'connection_id': connection_id,
                                            'agent_phone_number': agent_phone_number}}
        self.sleep = sleep
        self.client = httpx.AsyncClient(
            base_url=BASE, headers={'X-API-Key': api_key}, follow_redirects=False, trust_env=False,
            transport=transport, timeout=httpx.Timeout(connect=5, read=20, write=5, pool=3))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.client.aclose()

    async def _request(self, method, path, schema, **kwargs):
        try:
            async with self.client.stream(method, path, **kwargs) as response:
                if not response.is_success:
                    status = response.status_code
                    kind = {400: 'validation', 401: 'authentication', 402: 'insufficient_credits',
                            403: 'authorization', 404: 'not_found', 422: 'validation',
                            429: 'rate_limited'}.get(status, 'transient' if status >= 500 else 'unexpected_status')
                    raise SarvamError(kind, status, retry_after(response.headers.get('Retry-After'))
                                      if status == 429 else None)
                body = bytearray()
                async for chunk in response.aiter_bytes(65536):
                    body.extend(chunk)
                    if len(body) > 2_000_000:
                        raise SarvamError('oversized_response')
            return schema.model_validate_json(bytes(body))
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            raise SarvamError('unreachable') from None
        except httpx.HTTPError:
            raise SarvamError('transport') from None
        except ValidationError:
            raise SarvamError('malformed_response') from None

    async def create_call(self, call: OutboundCall) -> str:
        """Send one creation request. Sarvam documents no idempotency key, so it is never repeated here."""
        agent = {**self.agent, 'agent_variables': call.variables}
        if call.language:
            agent['app_overrides'] = {'initial_language_name': call.language}
        try:
            created = await self._request('POST', self.create_path, Created, json={
                'app_config': agent, 'user_config': {'user_phone_number': call.user_phone_number},
                'webhook_config': {'url': call.webhook_url, 'metadata': call.webhook_metadata},
            })
        except SarvamError as error:
            if error.category in {'validation', 'authentication', 'insufficient_credits', 'authorization',
                                  'not_found', 'rate_limited', 'unreachable'}:
                raise
            raise UncertainCall(error.category, error.status) from None
        return created.attempt_id

    async def find_attempts(self, call_reference: str, *, since: datetime, until: datetime) -> list[CallAttempt]:
        """Read attempts carrying Artioq's own reference. The provider caches identical reads for 60 seconds."""
        params = {'start_datetime': since.isoformat(), 'end_datetime': until.isoformat(), 'limit': 20,
                  'filter_conditions': json.dumps([{
                      'field': f'initial_agent_variables.{CALL_REFERENCE}', 'operator': 'equals',
                      'value': call_reference}])}
        for number in range(3):
            try:
                return (await self._request('GET', self.attempts_path, AttemptPage, params=params)).items
            except SarvamError as error:
                wait = error.retry_after if error.retry_after is not None else 2 ** number
                if (error.category not in {'rate_limited', 'transient', 'transport', 'unreachable'}
                        or number == 2 or wait > MAX_READ_WAIT):
                    raise
                await self.sleep(wait)

    # Sarvam documents none of these for instant outbound calls as of 24 December 2026.
    async def cancel_call(self):
        raise SarvamError('unsupported_capability')

    terminate_call = account_balance = cancel_call
