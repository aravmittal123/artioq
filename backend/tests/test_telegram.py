"""Telegram test channel against a Bot API double and a stateful courier double. No request leaves the process."""
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from itertools import count
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, text

from app import telegram_chat, tms_reconciliation, worker
from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.models import (Conversation, Job, Message, MessageDelivery, NDREvent, Shipment, TelegramLink, TelegramUpdate,
                        TimelineEvent)
from app.telegram import TelegramMessenger
from app.tms import Gateway
from voice_fixtures import Budget, World, day_word

postgres = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                              reason='requires explicitly enabled isolated PostgreSQL')
TOKEN = '123456:bot-token-canary-AAAA'
SECRET = 'webhook-secret-canary-' + 'x' * 32
TESTER, STRANGER = 700100200, 700999999
HOOK = '/api/v1/telegram/webhook'
updates = count(int(datetime.now(timezone.utc).timestamp() * 1000))


class Courier(World):
    """The shared world, plus the sandbox routes that create a test parcel and list its failed delivery."""

    def __init__(self, monkeypatch):
        super().__init__(monkeypatch, enable_voice=False)
        self.made = {}

    def dellivery(self, request):
        path = request.url.path
        if path == '/v1/sandbox/ndr':
            body = json.loads(request.content)
            awb = 'SBX' + uuid4().hex[:10].upper()
            self.made[awb] = {'ndr_id': f'ndr-{awb}', 'awb': awb, 'brand': 'Fixture', 'reason_code': body['reason_code'],
                              'attempt_no': 1, 'attempted_at': datetime.now(timezone.utc).isoformat(), 'payment_mode': 'COD',
                              'customer': {'name': body['customer_name'], 'preferred_language': body['language']}}
            return httpx.Response(200, json={'data': {'awb': awb}})
        if path == '/v1/ndr':
            rows = [self.made[request.url.params['awb']]]
            return httpx.Response(200, json={'data': rows, 'page': 1, 'per_page': 50, 'total': 1, 'next_page': None})
        return super().dellivery(request)


class Bot:
    """One approved Telegram account talking to the webhook, with a double of the Bot API."""

    def __init__(self, monkeypatch, client):
        self.world, self.client = Courier(monkeypatch), client
        self.sent, self.calls, self.on_send = [], [], None
        for name, value in dict(enable_telegram=True, telegram_bot_token=SecretStr(TOKEN), telegram_bot_username='artioq_test_bot',
                                telegram_webhook_secret=SecretStr(SECRET), telegram_test_allowlist=SecretStr(f'owner={TESTER}'),
                                public_base_url='https://artioq.example.com').items():
            monkeypatch.setattr(settings(), name, value)

        async def quiet(_):
            pass

        monkeypatch.setattr(telegram_chat, 'messenger', lambda: TelegramMessenger(
            TOKEN, transport=httpx.MockTransport(self.api), sleep=quiet))
        telegram_chat.sender_turns.clear(TESTER)
        self.base = f'/api/v1/tenants/{self.world.tenant}'

    def api(self, request):
        assert request.url.host == 'api.telegram.org' and request.url.path.startswith(f'/bot{TOKEN}/')
        method, body = request.url.path.rsplit('/', 1)[1], json.loads(request.content)
        self.calls.append((method, body))
        if method == 'sendMessage':
            if self.on_send and (answer := self.on_send(request)) is not None:
                return answer
            self.sent.append(body)
            return httpx.Response(200, json={'ok': True, 'result': {
                'message_id': len(self.sent), 'date': int(datetime.now(timezone.utc).timestamp())}})
        return httpx.Response(200, json={'ok': True, 'result': True})

    def update(self, words, *, sender=TESTER, update_id=None, secret=SECRET, date=None, chat='private', **message):
        body = {'update_id': next(updates) if update_id is None else update_id, 'message': {
            'message_id': 1, 'date': int((date or datetime.now(timezone.utc)).timestamp()),
            'from': {'id': sender, 'is_bot': False, 'first_name': 'Name-Canary'}, 'chat': {'id': sender, 'type': chat},
            **({} if words is None else {'text': words}), **message}}
        return self.client.post(HOOK, json=body, headers={'X-Telegram-Bot-Api-Secret-Token': secret} if secret else {})

    def say(self, words, **options):
        before = len(self.sent)
        response = self.update(words, **options)
        assert response.status_code == 200, response.text
        return self.sent[-1]['text'] if len(self.sent) > before else None

    def link(self, language='en', reason='CUSTOMER_NOT_REACHABLE'):
        response = self.client.post(self.base + '/telegram/tests', headers=self.world.admin,
                                    json={'language': language, 'reason': reason})
        assert response.status_code == 201, response.text
        return SimpleNamespace(**response.json())

    def start(self, **options):
        link = self.link(**options)
        self.say('/start ' + link.url.split('start=')[1])
        self.link_made = link
        return link

    def case(self, link=None):
        response = self.client.get(f'{self.base}/operations/cases/{(link or self.link_made).event_id}', headers=self.world.admin)
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def client():
    with TestClient(app) as value:
        yield value


@pytest.fixture
def bot(monkeypatch, client):
    return Bot(monkeypatch, client)


# Authentication and replay

@postgres
@pytest.mark.parametrize('secret', [None, '', 'wrong', SECRET + 'x'])
def test_webhook_refuses_a_missing_or_wrong_secret(bot, secret):
    assert bot.update('/start', secret=secret).status_code == 401
    assert not bot.calls


@postgres
def test_webhook_and_console_actions_are_closed_until_telegram_is_enabled(bot, monkeypatch):
    monkeypatch.setattr(settings(), 'enable_telegram', False)
    assert bot.update('/start').status_code == 404
    assert bot.client.post(bot.base + '/telegram/tests', headers=bot.world.admin,
                           json={'language': 'en', 'reason': 'ADDRESS_ISSUE'}).status_code == 409
    assert bot.client.get(bot.base + '/telegram', headers=bot.world.admin).json()['state'] == 'disabled'


def test_telegram_is_off_by_default():
    from app.config import Settings
    assert Settings.model_fields['enable_telegram'].default is False


@postgres
def test_webhook_stays_closed_when_the_secret_is_not_strong(bot, monkeypatch):
    monkeypatch.setattr(settings(), 'telegram_webhook_secret', SecretStr('short'))
    assert bot.update('/start', secret='short').status_code == 404


@postgres
def test_a_repeated_update_is_answered_once(bot):
    bot.start()
    same = next(updates)
    assert bot.say(f'Please deliver {day_word()} evening', update_id=same)
    before = len(bot.sent)
    assert bot.update(f'Please deliver {day_word()} evening', update_id=same).json() == {'status': 'duplicate'}
    assert len(bot.sent) == before
    assert sum(m['actor'] == 'customer' for m in bot.case()['messages']) == 1


@postgres
def test_an_update_still_being_handled_is_refused_so_telegram_repeats_it(bot):
    with SessionLocal.begin() as db:
        db.add(TelegramUpdate(update_id=(same := next(updates)), status='processing'))
    assert bot.update('/start', update_id=same).status_code == 503


@postgres
def test_a_crashed_turn_is_run_again_when_telegram_repeats_it(bot, monkeypatch):
    bot.start()
    same, real = next(updates), telegram_chat.recover_turn

    async def crash(*_, **__):
        raise RuntimeError('database went away')

    monkeypatch.setattr(telegram_chat, 'recover_turn', crash)
    assert bot.update(f'Please deliver {day_word()} evening', update_id=same).status_code == 503
    monkeypatch.setattr(telegram_chat, 'recover_turn', real)
    assert bot.say(f'Please deliver {day_word()} evening', update_id=same)


@postgres
@pytest.mark.parametrize('age', [timedelta(hours=2), timedelta(minutes=-30)])
def test_an_old_or_future_message_is_ignored(bot, age):
    bot.start()
    assert bot.say('STOP', date=datetime.now(timezone.utc) - age) is None
    assert not bot.case()['opted_out']


@postgres
@pytest.mark.parametrize('body', [{}, {'update_id': 'x'}, {'update_id': 5}, {'update_id': 6, 'message': {'chat': 1}}])
def test_an_unusable_update_is_accepted_and_ignored(bot, body):
    response = bot.client.post(HOOK, json=body, headers={'X-Telegram-Bot-Api-Secret-Token': SECRET})
    assert response.status_code == 200 and response.json() == {'status': 'ignored'}


# Who may talk to the bot

@postgres
def test_an_unapproved_account_gets_only_its_own_id_and_cannot_use_a_link(bot):
    link = bot.link()
    token = link.url.split('start=')[1]
    telegram_chat.stranger_replies.clear(STRANGER)
    reply = bot.say('/start ' + token, sender=STRANGER)
    assert str(STRANGER) in reply and link.awb not in reply
    assert bot.say('hello', sender=STRANGER) is None
    with SessionLocal() as db:
        assert db.scalar(select(TelegramLink.used_at).where(TelegramLink.tenant_id == bot.world.tenant)) is None
    assert bot.say('/start ' + token)  # The approved account can still use it.


@postgres
def test_groups_and_bots_are_ignored(bot):
    assert bot.say('/start', chat='group') is None
    assert bot.say('/start', **{'from': {'id': TESTER, 'is_bot': True}}) is None


@postgres
def test_nobody_is_messaged_before_they_press_start(bot):
    bot.link()
    assert not bot.calls


@postgres
def test_plain_start_explains_the_next_step(bot):
    assert 'console' in bot.say('/start')
    link = bot.start()
    assert link.awb in bot.say('/start')


# Binding

@postgres
def test_a_link_opens_one_sandbox_parcel_once(bot):
    link = bot.link(language='hi')
    token = link.url.split('start=')[1]
    assert link.url.startswith('https://t.me/artioq_test_bot?start=') and len(token) <= 64
    with SessionLocal() as db:
        row = db.scalar(select(TelegramLink).where(TelegramLink.tenant_id == bot.world.tenant))
        assert row.token_hash == sha256(token.encode()).hexdigest() and token not in str(vars(row))
    assert bot.say('/start ' + token)
    case = bot.case(link)
    assert case['state'] == 'CONTACTED' and case['language'] == 'hi' and case['telegram']['status'] == 'connected'
    assert [m['channel'] for m in case['messages']] == ['telegram']
    before = len(case['messages'])
    bot.say('/start ' + token)
    assert len(bot.case(link)['messages']) == before


@postgres
def test_a_used_link_cannot_be_taken_by_another_approved_account(bot, monkeypatch):
    monkeypatch.setattr(settings(), 'telegram_test_allowlist', SecretStr(f'owner={TESTER}, second={STRANGER}'))
    telegram_chat.sender_turns.clear(STRANGER)
    link = bot.start()
    reply = bot.say('/start ' + link.url.split('start=')[1], sender=STRANGER)
    assert 'expired' in reply and link.awb not in reply
    assert 'console' in bot.say('deliver tomorrow', sender=STRANGER)
    assert bot.case(link)['telegram']['tester'] == 'owner'


@postgres
def test_an_expired_or_invented_link_is_refused(bot):
    link = bot.link()
    with SessionLocal.begin() as db:
        db.query(TelegramLink).filter(TelegramLink.tenant_id == bot.world.tenant).update(
            {'expires_at': datetime.now(timezone.utc) - timedelta(seconds=1)})
    assert 'expired' in bot.say('/start ' + link.url.split('start=')[1])
    assert 'expired' in bot.say('/start ' + 'A' * 43)
    assert bot.case(link)['state'] == 'NEW' and not bot.case(link)['messages']


@postgres
def test_a_new_link_moves_the_chat_to_the_new_parcel(bot):
    first, second = bot.start(), bot.start()
    bot.say(f'Please deliver {day_word()} evening')
    assert bot.case(first)['telegram']['status'] == 'closed' and bot.case(first)['proposal'] is None
    assert bot.case(second)['proposal']['action'] == 'reattempt'


@postgres
def test_only_an_admin_of_the_linked_workspace_can_create_a_test(bot, monkeypatch):
    body = {'language': 'en', 'reason': 'ADDRESS_ISSUE'}
    assert bot.client.post(bot.base + '/telegram/tests', headers=bot.world.operator, json=body).status_code == 403
    assert bot.client.post(bot.base + '/telegram/tests', headers=bot.world.stranger, json=body).status_code == 403
    guest = {'Authorization': 'Bearer ' + bot.client.post('/api/v1/demo/session', json={}).json()['access_token']}
    own = bot.client.get('/api/v1/auth/me', headers=guest).json()['memberships'][0]['tenant_id']
    for tenant in (own, bot.world.tenant):
        for method, path, data in (('POST', 'tests', body), ('POST', 'connect', None), ('GET', '', None)):
            url = f'/api/v1/tenants/{tenant}/telegram' + (f'/{path}' if path else '')
            assert bot.client.request(method, url, headers=guest, json=data).status_code == 403
    monkeypatch.setattr(settings(), 'tms_tenant_id', str(uuid4()))
    assert bot.client.post(bot.base + '/telegram/tests', headers=bot.world.admin, json=body).status_code == 409
    assert not bot.world.made


# Recovery through the existing engine

FLOWS = [
    ('en', f'Please deliver {day_word()} evening', 'Yes please', 'reattempt'),
    ('hi', ('आज' if day_word() == 'today' else 'कल') + ' शाम को भेज दीजिए', 'हाँ', 'reattempt'),
    ('hinglish', ('aaj' if day_word() == 'today' else 'kal') + ' shaam ko bhej dena', 'haan', 'reattempt'),
    ('ta', ('இன்று' if day_word() == 'today' else 'நாளை') + ' மாலை அனுப்புங்கள்', 'ஆம்', 'reattempt'),
    ('en', 'Address is wrong. It is Plot 4, Nehru Colony, near Metro Station, pincode 110006', 'yes correct', 'address'),
    ('hinglish', 'cash nahi hai, UPI se pay kar sakta hoon?', 'haan bhej do', 'payment-mode'),
    ('en', "I don't want it, please cancel", 'Yes, cancel it', 'rto'),
    ('ta', 'எனக்கு இந்த பார்சல் வேண்டாம்', 'ஆம், திருப்பி அனுப்புங்கள்', 'rto'),
]


@postgres
@pytest.mark.parametrize('language,ask,answer,action', FLOWS)
def test_every_flow_needs_a_yes_and_makes_one_verified_change(bot, language, ask, answer, action):
    link = bot.start(language=language)
    offer = bot.say(ask)
    assert offer and not bot.world.writes
    assert bot.case()['proposal']['action'] == action
    done = bot.say(answer)
    assert [(write[0], write[1]) for write in bot.world.writes] == [(action, link.awb)]
    case = bot.case()
    assert case['state'] == 'RESOLVED' and case['proposal']['operation'] == 'verified' and case['language'] == language
    assert case['stages'][-1]['status'] == 'verified'
    assert [m['text'] for m in case['messages'] if m['actor'] == 'customer'] == [ask, answer]
    assert all(m['delivery'] == 'sent' for m in case['messages'] if m['actor'] == 'agent')
    if action == 'payment-mode':
        assert 'https://pay.example/link-canary' in done
        assert 'link-canary' not in json.dumps(case)  # Sent to the customer, never shown or stored.
    bot.say(answer)
    assert len(bot.world.writes) == 1


@postgres
def test_an_unserviceable_pin_is_refused_before_any_offer(bot, monkeypatch):
    bot.start(reason='ADDRESS_ISSUE')
    real = bot.world.dellivery
    monkeypatch.setattr(bot.world, 'dellivery', lambda request: httpx.Response(200, json={
        'pincode': '744301', 'valid': True, 'serviceable': False}) if 'pincodes' in request.url.path else real(request))
    from app import evaluator
    monkeypatch.setattr(evaluator, 'gateway_for', lambda key: Gateway(key, Budget(), transport=httpx.MockTransport(bot.world.dellivery)))
    assert 'cannot deliver to that PIN' in bot.say('Address is wrong. It is Plot 4, Nehru Colony, Delhi, pincode 744301')
    bot.say('yes')
    assert not bot.world.writes


@postgres
def test_a_yes_written_before_the_offer_arrived_confirms_nothing(bot):
    bot.start()
    bot.say(f'Please deliver {day_word()} evening')
    bot.say('yes', date=datetime.now(timezone.utc) - timedelta(minutes=5))
    assert not bot.world.writes


@postgres
@pytest.mark.parametrize('answer,status', [
    (httpx.Response(500, json={}), 'uncertain'), (httpx.Response(403, json={'ok': False}), 'failed')])
def test_a_yes_to_an_offer_that_was_not_delivered_confirms_nothing(bot, answer, status):
    bot.start()
    bot.on_send = lambda _: answer
    bot.say(f'Please deliver {day_word()} evening')
    assert bot.case()['messages'][-1]['delivery'] == status
    bot.on_send = None
    offer = bot.say('yes')
    assert not bot.world.writes and offer
    bot.say('yes')
    assert [write[0] for write in bot.world.writes] == ['reattempt']


@postgres
def test_stop_ends_contact_tells_the_courier_once_and_silences_the_bot(bot):
    bot.start()
    assert 'opted out' in bot.say('STOP')
    before = len(bot.sent)
    for words in ('STOP', f'deliver {day_word()} evening', 'yes', '/start'):
        bot.say(words)
    assert len(bot.sent) == before
    assert [write[0] for write in bot.world.writes] == ['opt-out'] and bot.case()['opted_out']


@postgres
def test_a_person_can_take_over_and_reply_in_telegram(bot):
    bot.start()
    bot.say('I want to talk to a person')
    case = bot.case()
    assert case['human_requested']
    root = f"{bot.base}/conversations/{case['conversation_id']}/ownership/"
    assert bot.client.post(root + 'takeover', headers=bot.world.admin, json={}).status_code == 200
    assert bot.say('Is anyone there?')
    assert bot.say('Hello?') is None  # Told once, then left to the person.
    sent = bot.client.post(f"{bot.base}/operations/conversations/{case['conversation_id']}/messages",
                           headers=bot.world.admin, json={'text': 'I am here now.'})
    assert sent.status_code == 201 and bot.sent[-1]['text'] == 'I am here now.' and bot.sent[-1]['chat_id'] == TESTER
    last = bot.case()['messages'][-1]
    assert (last['actor'], last['channel'], last['delivery']) == ('operator', 'telegram', 'sent')
    assert [m['text'] for m in bot.case()['messages'] if m['actor'] == 'customer'][-2:] == ['Is anyone there?', 'Hello?']
    assert bot.client.post(root + 'release', headers=bot.world.admin, json={}).status_code == 200
    assert bot.say(f'deliver {day_word()} evening')


@postgres
def test_a_lost_courier_answer_is_settled_by_reading_and_the_customer_is_told_once(bot, monkeypatch):
    bot.start()
    bot.say(f'Please deliver {day_word()} evening')
    down = {'on': False}
    real = bot.world.dellivery

    def flaky(request):
        if request.method == 'POST':
            down['on'] = True
            real(request)
        if down['on']:
            raise httpx.ReadTimeout('lost', request=request)
        return real(request)

    from app import evaluator
    monkeypatch.setattr(evaluator, 'gateway_for', lambda key: Gateway(
        key, Budget(), transport=httpx.MockTransport(flaky), jitter=lambda *_: 0))
    bot.say('yes')
    assert bot.case()['uncertain'] and len(bot.world.writes) == 1
    monkeypatch.setattr(settings(), 'enable_tms_reconciliation', True)
    monkeypatch.setattr(tms_reconciliation, 'Gateway', lambda key, budget: Gateway(
        key, Budget(), transport=httpx.MockTransport(real)))
    with SessionLocal.begin() as db:
        db.query(Job).filter(Job.tenant_id != bot.world.tenant).update({'status': 'cancelled'})
        db.query(Job).filter(Job.tenant_id == bot.world.tenant, Job.kind != 'tms_reconcile').update({'status': 'cancelled'})
    bot.world.make_due('tms_reconcile')
    before = len(bot.sent)
    worker.run_batch()
    worker.run_batch()
    assert bot.case()['state'] == 'RESOLVED' and len(bot.world.writes) == 1
    assert [item['text'] for item in bot.sent[before:]] == ['The courier confirmed the new delivery slot.']


@postgres
def test_non_text_and_oversized_messages_change_nothing(bot):
    bot.start()
    assert 'text' in bot.say(None, photo=[{}])
    assert 'shorter' in bot.say('a' * 2001)
    assert bot.case()['state'] == 'CONTACTED'


# Provider failures

def run(coroutine):
    import asyncio
    return asyncio.run(coroutine)


def sender(answers):
    calls = []

    def api(request):
        calls.append(request)
        answer = answers[min(len(calls), len(answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def quiet(_):
        pass

    return TelegramMessenger(TOKEN, transport=httpx.MockTransport(api), sleep=quiet), calls


GOOD = httpx.Response(200, json={'ok': True, 'result': {'message_id': 7, 'date': 1_700_000_000}})


@pytest.mark.parametrize('first,tries', [
    (httpx.ConnectError('no route'), 2),
    (httpx.Response(429, json={'ok': False, 'parameters': {'retry_after': 1}}), 2)])
def test_a_message_that_certainly_was_not_sent_is_tried_again(first, tries):
    messenger, calls = sender([first, GOOD])
    assert run(messenger.send('1', 'hello')).id == '7' and len(calls) == tries


@pytest.mark.parametrize('answer,category,uncertain', [
    (httpx.ReadTimeout('slow'), 'no_answer', True), (httpx.Response(502), 'server_error', True),
    (httpx.Response(200, text='not json'), 'invalid_answer', True), (httpx.Response(403, json={}), 'blocked', False),
    (httpx.Response(400, json={}), 'rejected', False), (httpx.Response(401, json={}), 'credentials', False),
    (httpx.Response(429, json={'parameters': {'retry_after': 600}}), 'rate_limited', False)])
def test_an_unclear_or_refused_send_is_never_repeated(answer, category, uncertain):
    from app.telegram import MessagingError
    messenger, calls = sender([answer])
    with pytest.raises(MessagingError) as raised:
        run(messenger.send('1', 'hello'))
    assert (raised.value.category, raised.value.uncertain) == (category, uncertain) and len(calls) == 1
    # A chained transport error would carry the address, and the address holds the token.
    assert TOKEN not in repr(raised.value) and (raised.value.__context__ is None or raised.value.__suppress_context__)


@postgres
def test_tokens_accounts_and_words_never_reach_the_logs(bot, caplog):
    caplog.set_level(logging.INFO)
    link = bot.start()
    bot.on_send = lambda request: (_ for _ in ()).throw(httpx.ReadTimeout(str(request.url), request=request))
    bot.say('words-canary')
    for secret in (TOKEN, SECRET, str(TESTER), 'words-canary', 'Name-Canary', link.url.split('start=')[1]):
        assert secret not in caplog.text


# Console

@postgres
def test_connect_registers_the_webhook_without_showing_a_secret(bot):
    response = bot.client.post(bot.base + '/telegram/connect', headers=bot.world.admin)
    assert response.status_code == 200 and TOKEN not in response.text and SECRET not in response.text
    method, body = bot.calls[0]
    assert method == 'setWebhook' and body == {
        'url': 'https://artioq.example.com' + HOOK, 'secret_token': SECRET, 'allowed_updates': ['message'],
        'max_connections': 1, 'drop_pending_updates': True}
    assert bot.client.post(bot.base + '/telegram/connect', headers=bot.world.operator).status_code == 403


@postgres
def test_status_names_what_is_missing_but_no_value(bot, monkeypatch):
    ready = bot.client.get(bot.base + '/telegram', headers=bot.world.admin)
    assert ready.json()['state'] == 'configured' and ready.json()['testers'] == ['owner'] and str(TESTER) not in ready.text
    monkeypatch.setattr(settings(), 'telegram_test_allowlist', SecretStr(''))
    monkeypatch.setattr(settings(), 'telegram_bot_token', SecretStr(''))
    assert bot.client.get(bot.base + '/telegram', headers=bot.world.admin).json()['missing'] == [
        'TELEGRAM_BOT_TOKEN', 'TELEGRAM_TEST_ALLOWLIST']


@postgres
def test_test_chats_show_in_the_inbox_and_stay_out_of_every_operational_number(bot):
    read = lambda path: bot.client.get(f'{bot.base}/operations/{path}', headers=bot.world.admin).json()
    numbers = lambda: ({k: v for k, v in read('analytics').items() if k != 'generated_at'}, read('overview'),
                       read('queue')['total'], read('activity'))
    before = numbers()
    link = bot.start()
    bot.say(f'Please deliver {day_word()} evening')
    bot.say('yes')
    assert numbers() == before
    items = {item['event_id']: item for item in read('inbox')['items']}
    assert items[link.event_id]['channel'] == 'telegram' and not items[link.event_id]['simulated']
    assert [item['event_id'] for item in read('inbox?view=telegram')['items']] == [link.event_id]
    timeline = bot.case()['timeline']
    assert 'telegram_connected' in [event['type'] for event in timeline]
    assert {event['source'] for event in timeline if event['type'] == 'customer_turn'} == {'telegram'}
    assert bot.case()['telegram']['tester'] == 'owner'


@postgres
def test_the_simulator_never_writes_to_a_telegram_test(bot, monkeypatch):
    link = bot.link()
    monkeypatch.setattr(settings(), 'enable_outreach_simulator', True)
    with SessionLocal.begin() as db:
        db.query(Job).filter(Job.tenant_id != bot.world.tenant).update({'status': 'cancelled'})
    worker.run_batch()
    assert not bot.case(link)['messages']


@postgres
def test_long_numbers_in_a_message_are_not_stored(bot):
    bot.start()
    bot.say('call me on +91 98765 43210')
    assert '43210' not in json.dumps(bot.case())
