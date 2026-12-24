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



def test_postal_snapshot_is_offline_deduplicated_and_reloaded(tmp_path):
    from app.postal_directory import directory_codes, postal_exists
    from app.pin_verification import Check, PINVerification, verify_pin

    path = tmp_path / 'directory.csv'
    path.write_text('OfficeName, Pincode\nOffice A,110001\nOffice B,110001\n', encoding='utf-8')
    stat = path.stat()
    assert directory_codes(path, stat.st_mtime_ns, stat.st_size) == {'110001'}
    assert postal_exists('110001', str(path)) is True
    assert postal_exists('560001', str(path)) is False
    assert asyncio.run(verify_pin('560001', None, directory=str(path), max_age_days=90)) == PINVerification(
        Check.YES, Check.NO, Check.UNKNOWN)
    path.write_text('Pincode\n560001\n', encoding='utf-8')
    assert postal_exists('560001', str(path)) is True
    path.unlink()
    assert asyncio.run(verify_pin('560001', None, directory=str(path), max_age_days=90)) == PINVerification(
        Check.YES, Check.UNKNOWN, Check.UNKNOWN)


def test_stale_and_malformed_postal_data_are_unknown(tmp_path):
    import os
    import time
    from app.pin_verification import Check, PINVerification, verify_pin

    path = tmp_path / 'directory.csv'
    for csv, age_days in [('Pincode\n110001\n', 91), ('Pincode\nmalformed\n', 0)]:
        path.write_text(csv, encoding='utf-8')
        stamp = time.time() - age_days * 86400
        os.utime(path, (stamp, stamp))
        result = asyncio.run(verify_pin('110001', None, directory=str(path), max_age_days=90))
        assert result == PINVerification(Check.YES, Check.UNKNOWN, Check.UNKNOWN)
        assert result.address_issue(postal_required=True) == 'postal_unavailable'


@pytest.mark.parametrize('fault', ['timeout', 'malformed', 'unavailable'])
def test_valid_postal_pin_can_have_unknown_carrier_status(tmp_path, fault):
    from app.pin_verification import Check, PINVerification, verify_pin

    path = tmp_path / 'directory.csv'
    path.write_text('Pincode\n110001\n', encoding='utf-8')

    def handle(request):
        if fault == 'timeout':
            raise httpx.ReadTimeout('fixture', request=request)
        if fault == 'malformed':
            return httpx.Response(200, json={'pincode': '110001', 'valid': True, 'serviceable': 'yes'})
        return httpx.Response(503)

    async def verify():
        async with Gateway('synthetic-key', Budget(), transport=httpx.MockTransport(handle), deadline=.05) as gateway:
            return await verify_pin('110001', gateway, directory=str(path), max_age_days=90)

    result = asyncio.run(verify())
    assert result == PINVerification(Check.YES, Check.YES, Check.UNKNOWN)
    assert result.address_issue(postal_required=True) == 'courier_unavailable'


def test_carrier_success_never_sets_postal_existence():
    from app.pin_verification import Check, PINVerification, verify_pin

    class Carrier:
        async def serviceable(self, pincode):
            assert pincode == '110001'
            return True

    assert asyncio.run(verify_pin(None, None, directory='', max_age_days=90)) == PINVerification(Check.UNKNOWN)
    assert asyncio.run(verify_pin('０11001', None, directory='', max_age_days=90)) == PINVerification(Check.NO)
    assert asyncio.run(verify_pin('110001', Carrier(), directory='', max_age_days=90)) == PINVerification(
        Check.YES, Check.UNKNOWN, Check.YES)
