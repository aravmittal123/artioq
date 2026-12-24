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


def test_postal_existence_uses_directory_and_missing_is_distinct(tmp_path, monkeypatch):
    from app.config import settings
    from app.evaluator_actions import postal_issue
    from app.postal_directory import postal_exists

    directory = tmp_path / 'directory.csv'
    directory.write_text('OfficeName, Pincode\nSynthetic Office,110001\n', encoding='utf-8')
    monkeypatch.setattr(settings(), 'postal_directory_csv', str(directory))
    assert postal_exists('110001', str(directory)) is True
    assert postal_issue('110001') is None
    assert postal_issue('560001') == 'pincode_unknown'
    assert postal_exists('110001', '') is None
    directory.unlink()
    assert postal_issue('110001') == 'postal_unavailable'
