"""Request limits and response headers applied to every route."""
import time
from collections import deque
from threading import Lock

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse

MAX_BODY_BYTES = 262_144
HEADERS = {
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'no-referrer',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
}
CONTENT_POLICY = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; object-src 'none'; "
                  "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


class TooLarge(Exception):
    pass


class WebSecurity:
    def __init__(self, app, *, production):
        self.app, self.production = app, production

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        length = dict(scope['headers']).get(b'content-length', b'0')
        if not length.isdigit() or int(length) > MAX_BODY_BYTES:
            return await JSONResponse({'detail': 'Request is too large'}, status_code=413)(scope, receive, send)
        received, started = 0, False

        async def limited():
            nonlocal received
            message = await receive()
            received += len(message.get('body', b''))
            if received > MAX_BODY_BYTES:
                raise TooLarge
            return message

        async def secured(message):
            nonlocal started
            if message['type'] == 'http.response.start':
                started = True
                headers = MutableHeaders(scope=message)
                for name, value in HEADERS.items():
                    headers.setdefault(name, value)
                if self.production:  # Local API documentation loads its assets from a CDN.
                    headers.setdefault('Content-Security-Policy', CONTENT_POLICY)
                    headers.setdefault('Strict-Transport-Security', 'max-age=31536000')
                if scope['path'].startswith('/assets/') and message['status'] == 200:
                    headers.setdefault('Cache-Control', 'public, max-age=31536000, immutable')  # Names carry a content hash.
                if scope['path'].startswith(('/api/', '/internal/')):
                    headers.setdefault('Cache-Control', 'no-store')
            await send(message)

        try:
            await self.app(scope, limited, secured)
        except TooLarge:
            if not started:
                await JSONResponse({'detail': 'Request is too large'}, status_code=413)(scope, receive, send)


class Throttle:
    """Sliding window kept in memory. It resets on restart and applies per process."""

    def __init__(self, limit, seconds, max_keys=5000):
        self.limit, self.seconds, self.max_keys = limit, seconds, max_keys
        self.hits, self.lock = {}, Lock()

    def _recent(self, key):
        cutoff = time.monotonic() - self.seconds
        hits = self.hits.get(key)
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if hits is not None and not hits:
            del self.hits[key]
        return self.hits.get(key)

    def blocked(self, key):
        with self.lock:
            return len(self._recent(key) or ()) >= self.limit

    def hit(self, key):
        with self.lock:
            if self._recent(key) is None:
                if len(self.hits) >= self.max_keys:
                    self.hits.pop(next(iter(self.hits)))
                self.hits[key] = deque()
            self.hits[key].append(time.monotonic())

    def clear(self, key=None):
        with self.lock:
            self.hits.clear() if key is None else self.hits.pop(key, None)
