"""Sarvam contract tests. Responses copy the documented schemas; faults marked synthetic are injected."""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import voice_live
from app.config import Settings
from app.sarvam import BASE, OutboundCall, SarvamError, SarvamVoice, UncertainCall, status_for

NOW = datetime(2026, 12, 24, 8, tzinfo=timezone.utc)
CALL = dict(org_id='org', workspace_id='ws', app_id='agent', app_version=3, connection_id='Vobiz-1',
            agent_phone_number='+918000000000')
# Field names from docs.sarvam.ai/api-reference/analytics/attempts, read 24 Dec 2026.
ATTEMPT = {'attempt_id': 'a-1', 'interaction_id': '20261224/abc', 'user_contact': '+919876543210',
           'connectivity_status': 'connected', 'failure_reason': 'NO_FAILURE_REASON', 'ended_by': 'USER_ENDS',
           'duration_in_seconds': 54.6, 'start_datetime': '2026-12-24T08:00:05',
           'end_datetime': '2026-12-24T08:01:00', 'language_name': 'Hindi', 'num_messages': 9,
           'channel_direction': 'outbound', 'agent_variables': {}}


def page(*items):
    return {'items': list(items), 'total': len(items), 'limit': 20, 'offset': 0,
            'next_page_uri': '', 'prev_page_uri': ''}


async def no_sleep(_):
    pass


def run(handler, action, **options):
    async def inner():
        async with SarvamVoice('secret-canary', **CALL, transport=httpx.MockTransport(handler),
                               sleep=no_sleep, **options) as voice:
            return await action(voice)
    return asyncio.run(inner())


def create(voice, number='+919876543210'):
    return voice.create_call(OutboundCall(
        user_phone_number=number, variables={'artioq_call_ref': 'c-1'},
        webhook_url='https://artioq.example/hook', webhook_metadata={'token': 't'}, language='Hindi'))


def find(voice):
    return voice.find_attempts('c-1', since=NOW - timedelta(hours=1), until=NOW)


def test_outbound_request_matches_documented_contract():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={'attempt_id': 'a-1'})

    assert run(handler, create) == 'a-1'
    request = seen[0]
    assert str(request.url) == BASE + '/outbounds/v1/orgs/org/workspaces/ws/outbounds'
    assert request.method == 'POST' and request.headers['X-API-Key'] == 'secret-canary'
    assert json.loads(request.content) == {
        'app_config': {'app_id': 'agent', 'app_version': 3, 'app_type': 'agent',
                       'connection_config': {'connection_id': 'Vobiz-1', 'agent_phone_number': '+918000000000'},
                       'agent_variables': {'artioq_call_ref': 'c-1'},
                       'app_overrides': {'initial_language_name': 'Hindi'}},
        'user_config': {'user_phone_number': '+919876543210'},
        'webhook_config': {'url': 'https://artioq.example/hook', 'metadata': {'token': 't'}},
    }


def test_environment_settings_build_the_request_the_dashboard_generates(monkeypatch):
    """Same nesting as the cURL from the owner's dashboard, 26 December 2026. Every identifier here is invented."""
    saved = {
        'SARVAM_API_KEY': 'secret-canary', 'SARVAM_ORG_ID': '00000000-aaaa-7000-8000-000000000001',
        'SARVAM_WORKSPACE_ID': '00000000-bbbb-7000-8000-000000000002', 'SARVAM_APP_ID': 'Example-NDR--00000000-0000',
        'SARVAM_APP_VERSION': '2', 'SARVAM_CONNECTION_ID': '00000000-e2-00000000-0000',
        'SARVAM_AGENT_PHONE_NUMBER': '+917900000000'}
    for name, value in saved.items():
        monkeypatch.setenv(name, value)
    config = Settings(_env_file=None)
    monkeypatch.setattr(voice_live, 'settings', lambda: config)
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={'attempt_id': 'a-1'})

    async def send():
        async with SarvamVoice(**voice_live.provider_options(), transport=httpx.MockTransport(handler)) as voice:
            return await voice.create_call(OutboundCall(
                user_phone_number='+919876543210', variables={'artioq_call_ref': 'ref', 'artioq_session': 'session'},
                webhook_url='https://artioq.example/hook', webhook_metadata={'artioq_call_ref': 'ref'}))

    assert asyncio.run(send()) == 'a-1'
    [request] = seen
    assert request.method == 'POST' and str(request.url) == (
        'https://apps.sarvam.ai/api/outbounds/v1/orgs/00000000-aaaa-7000-8000-000000000001'
        '/workspaces/00000000-bbbb-7000-8000-000000000002/outbounds')
    assert request.headers['X-API-Key'] == 'secret-canary' and request.headers['Content-Type'] == 'application/json'
    assert 'Authorization' not in request.headers and b'secret-canary' not in request.content
    assert json.loads(request.content) == {
        'app_config': {
            'app_id': 'Example-NDR--00000000-0000', 'app_version': 2, 'app_type': 'agent',
            'connection_config': {'connection_id': '00000000-e2-00000000-0000', 'agent_phone_number': '+917900000000'},
            'agent_variables': {'artioq_call_ref': 'ref', 'artioq_session': 'session'}},
        'user_config': {'user_phone_number': '+919876543210'},
        'webhook_config': {'url': 'https://artioq.example/hook', 'metadata': {'artioq_call_ref': 'ref'}},
    }


@pytest.mark.parametrize('number', ['9876543210', '+911234567890', '+14155550100', '+91 9876543210', ''])
def test_invalid_destination_never_leaves_the_process(number):
    with pytest.raises(ValueError):
        run(lambda request: pytest.fail('request sent'), lambda voice: create(voice, number))


def test_missing_configuration_is_rejected():
    with pytest.raises(SarvamError, match='missing_configuration'):
        SarvamVoice('', **CALL)
    with pytest.raises(SarvamError, match='missing_configuration'):
        SarvamVoice('key', **{**CALL, 'app_version': 0})


@pytest.mark.parametrize('status,category', [
    (400, 'validation'), (401, 'authentication'), (402, 'insufficient_credits'), (403, 'authorization'),
    (404, 'not_found'), (422, 'validation'), (429, 'rate_limited'),
])
def test_definite_rejections_are_not_uncertain_and_never_retried(status, category):
    sent = []

    def handler(request):
        sent.append(1)
        return httpx.Response(status, json={'detail': '+919876543210'}, headers={'Retry-After': '60'})

    with pytest.raises(SarvamError) as caught:
        run(handler, create)
    assert caught.value.category == category and not isinstance(caught.value, UncertainCall)
    assert len(sent) == 1 and '9876543210' not in str(caught.value)
    assert caught.value.retry_after == (60 if status == 429 else None)


def timeout(request):
    raise httpx.ReadTimeout('synthetic', request=request)


@pytest.mark.parametrize('fault', [
    timeout,
    lambda request: httpx.Response(500, json={'detail': 'x'}),
    lambda request: httpx.Response(200, text='<html>'),
    lambda request: httpx.Response(200, json={}),
    lambda request: httpx.Response(200, json={'attempt_id': ''}),
    lambda request: httpx.Response(302, headers={'Location': 'https://elsewhere.example'}),
], ids=['lost-response', 'server-error', 'not-json', 'missing-id', 'empty-id', 'redirect'])
def test_ambiguous_creation_is_uncertain_and_sent_once(fault):
    sent = []

    def handler(request):
        sent.append(1)
        return fault(request)

    with pytest.raises(UncertainCall):
        run(handler, create)
    assert len(sent) == 1


def test_connection_failure_before_sending_is_not_uncertain():
    def handler(request):
        raise httpx.ConnectError('synthetic', request=request)

    with pytest.raises(SarvamError) as caught:
        run(handler, create)
    assert caught.value.category == 'unreachable' and not isinstance(caught.value, UncertainCall)


def test_attempt_lookup_filters_on_artioq_reference_and_drops_contact():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=page(ATTEMPT))

    [attempt] = run(handler, find)
    assert seen[0].url.path == '/api/analytics/v1/org/ws/agent/attempts'
    assert json.loads(seen[0].url.params['filter_conditions']) == [
        {'field': 'initial_agent_variables.artioq_call_ref', 'operator': 'equals', 'value': 'c-1'}]
    assert seen[0].url.params['start_datetime'].endswith('+00:00')
    assert attempt.attempt_id == 'a-1' and attempt.duration_ms == 54600
    assert '9876543210' not in repr(attempt)
    assert status_for(attempt) == 'completed'


def test_lookup_retries_reads_and_honours_short_retry_after():
    replies = [httpx.Response(429, json={'detail': 'x'}, headers={'Retry-After': '2'}),
               httpx.Response(503, json={'detail': 'x'}), httpx.Response(200, json=page())]
    assert run(lambda request: replies.pop(0), find) == []


def test_lookup_surfaces_long_retry_after_without_waiting():
    sent = []

    def handler(request):
        sent.append(1)
        return httpx.Response(429, json={'detail': 'x'}, headers={'Retry-After': '600'})

    with pytest.raises(SarvamError) as caught:
        run(handler, find)
    assert caught.value.retry_after == 600 and len(sent) == 1


@pytest.mark.parametrize('change,expected', [
    ({}, 'completed'), ({'connectivity_status': 'no_answer', 'end_datetime': None}, 'no_answer'),
    ({'connectivity_status': 'busy'}, 'busy'), ({'connectivity_status': 'failed'}, 'failed'),
    ({'end_datetime': None}, None), ({'connectivity_status': 'something_new'}, None),
    ({'connectivity_status': None}, None), ({'duration_in_seconds': None}, None),
])
def test_only_documented_terminal_evidence_is_mapped(change, expected):
    [attempt] = run(lambda request: httpx.Response(200, json=page({**ATTEMPT, **change})), find)
    assert status_for(attempt) == expected


@pytest.mark.parametrize('name', ['cancel_call', 'terminate_call', 'account_balance'])
def test_undocumented_capabilities_are_reported_unsupported(name):
    with pytest.raises(SarvamError, match='unsupported_capability'):
        run(lambda request: pytest.fail('request sent'), lambda voice: getattr(voice, name)())


def test_errors_and_logs_exclude_credentials_and_contact(caplog):
    caplog.set_level(logging.DEBUG)

    def handler(request):
        return httpx.Response(500, json={'detail': 'secret-canary +919876543210'})

    with pytest.raises(UncertainCall) as caught:
        run(handler, create)
    assert not any(value in repr(caught.value) + caplog.text for value in ('secret-canary', '9876543210'))
