import asyncio

import httpx
import pytest

from app.tms import Gateway, TMSError


class Budget:
    async def acquire(self, *, bulk):
        assert bulk is False


def test_carrier_validity_and_serviceability_are_separate():
    calls = []

    def handle(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={'pincode': '110001', 'valid': True, 'serviceable': False})

    async def verify():
        async with Gateway('synthetic-key', Budget(), transport=httpx.MockTransport(handle)) as gateway:
            result = await gateway.check_serviceability('110001')
            assert result.valid is True
            assert result.serviceable is False
            with pytest.raises(TMSError, match='validation'):
                await gateway.check_serviceability('11001')
            with pytest.raises(TMSError, match='malformed_response'):
                await gateway.check_serviceability('560001')

    asyncio.run(verify())
    assert calls == ['/v1/pincodes/110001', '/v1/pincodes/560001']
