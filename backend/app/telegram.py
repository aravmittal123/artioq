"""Telegram Bot API transport. The token is part of the address, so no address or raw error may leave this module."""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

BASE = 'https://api.telegram.org'
MAX_TEXT = 4096  # Telegram's limit for one message.
MAX_WAIT_SECONDS = 5
ATTEMPTS = 3


class MessagingError(Exception):
    """`uncertain` means that Telegram may have delivered the message, so it must not be sent again."""

    def __init__(self, category: str, uncertain: bool = False):
        self.category, self.uncertain = category, uncertain
        super().__init__(category)


@dataclass(frozen=True)
class SentMessage:
    id: str
    at: datetime


class TelegramMessenger:
    def __init__(self, token, *, transport=None, sleep=asyncio.sleep):
        self._token, self._transport, self._sleep = token, transport, sleep

    async def _call(self, method, payload):
        async with httpx.AsyncClient(transport=self._transport, trust_env=False, follow_redirects=False,
                                     timeout=httpx.Timeout(10, connect=4)) as client:
            for number in range(1, ATTEMPTS + 1):
                wait, error = number, MessagingError('unreachable')
                try:
                    response = await client.post(f'{BASE}/bot{self._token}/{method}', json=payload)
                except (httpx.ConnectError, httpx.ConnectTimeout):
                    response = None  # Nothing was sent, so another try cannot repeat a message.
                except httpx.HTTPError:
                    raise MessagingError('no_answer', uncertain=True) from None
                if response is not None:
                    if response.status_code >= 500:
                        raise MessagingError('server_error', uncertain=True)
                    try:
                        body = response.json()
                    except ValueError:
                        body = None
                    if not isinstance(body, dict):
                        raise MessagingError('invalid_answer', uncertain=response.is_success)
                    if response.is_success and body.get('ok'):
                        return body.get('result')
                    if response.status_code != 429:
                        raise MessagingError({401: 'credentials', 404: 'credentials', 403: 'blocked'}.get(
                            response.status_code, 'rejected'))
                    error = MessagingError('rate_limited')
                    wait = (body.get('parameters') or {}).get('retry_after', MAX_WAIT_SECONDS + 1)
                if number == ATTEMPTS or wait > MAX_WAIT_SECONDS:
                    raise error
                await self._sleep(wait)

    async def send(self, recipient: str, text: str) -> SentMessage:
        result = await self._call('sendMessage', {'chat_id': int(recipient), 'text': text[:MAX_TEXT],
                                                  'link_preview_options': {'is_disabled': True}})
        try:
            return SentMessage(str(result['message_id']), datetime.fromtimestamp(result['date'], timezone.utc))
        except (KeyError, TypeError, ValueError):
            raise MessagingError('invalid_answer', uncertain=True) from None

    async def set_webhook(self, url: str, secret: str) -> None:
        # One connection keeps a customer's messages in order.
        await self._call('setWebhook', {'url': url, 'secret_token': secret, 'allowed_updates': ['message'],
                                        'max_connections': 1, 'drop_pending_updates': True})
