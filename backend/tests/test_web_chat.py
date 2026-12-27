"""The web chat as a customer uses it, the administrator's sandbox test, and the same conversation on every channel.

The courier and Telegram are doubles. No request leaves the process.
"""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import web_chat_test
from app.config import settings
from app.db import SessionLocal, engine
from app.demo import SCENARIOS
from app.demo_data import REASONS
from app.main import app
from app.models import Conversation, Message, Proposal
from app.recovery import INDIA_TIME
from test_guest_demo import THROTTLES, Guest
from test_telegram import Bot, Courier
from test_voice_tools import answer as answer_call
from voice_fixtures import day_word

pytestmark = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                                reason='requires explicitly enabled isolated PostgreSQL')
EVENING = f'Please deliver {day_word()} evening'
MORNING = f'No, {day_word()} morning'


@pytest.fixture
def client():
    for throttle in THROTTLES:
        throttle.clear()
    with TestClient(app) as value:
        yield value


class SandboxChat:
    """An administrator's web chat about one disposable sandbox parcel."""

    def __init__(self, client, world, language='en', reason='CUSTOMER_NOT_REACHABLE'):
        self.client, self.world = client, world
        self.base = f'/api/v1/tenants/{world.tenant}'
        response = client.post(self.base + '/web-tests', headers=world.admin, json={'language': language, 'reason': reason})
        assert response.status_code == 201, response.text
        self.link = SimpleNamespace(**response.json())
        self.conversation = self.link.chat_path.split('conversation=')[1].split('#')[0]
        self.url = f'/api/v1/customer/recovery/{self.conversation}'
        self.headers = {'Authorization': 'Bearer ' + self.link.chat_path.split('token=')[1]}

    def view(self):
        response = self.client.get(self.url, headers=self.headers)
        assert response.status_code == 200
        return response.json()

    def say(self, words, **body):
        body = {'proposal_id': self.view()['proposal_id'], 'message_id': str(uuid4()), **body}
        response = self.client.post(self.url + '/messages', headers=self.headers, json={'text': words, **body})
        assert response.status_code == 200, response.text
        return response.json()

    def case(self):
        return self.client.get(f'{self.base}/operations/cases/{self.link.event_id}', headers=self.world.admin).json()

    def owner(self, action):
        response = self.client.post(f'{self.base}/conversations/{self.conversation}/ownership/{action}',
                                    headers=self.world.admin, json={})
        assert response.status_code == 200, response.text


@pytest.fixture
def world(monkeypatch):
    world = Courier(monkeypatch)
    web_chat_test.new_tests.clear()
    return world


# What the customer sees in the public chat

def test_every_failure_reason_the_courier_reports_can_be_tried():
    assert {reason for _, _, reason in SCENARIOS.values()} == set(REASONS)


def test_a_refreshed_page_shows_the_same_conversation_and_continues_it(client):
    guest = Guest(client)
    record = guest.start()
    before = guest.say(record['conversation_id'], EVENING).json()['case']
    after = guest.get(f'{guest.base}/operations/cases/{record["event_id"]}').json()
    assert [(m['actor'], m['text']) for m in after['messages']] == [(m['actor'], m['text']) for m in before['messages']]
    assert after['messages'][1]['text'] == EVENING and after['proposal'] == before['proposal'] and after['courier'] == 'simulated'
    done = guest.say(record['conversation_id'], 'yes').json()
    assert done['verified'] and done['case']['state'] == 'RESOLVED'
    in_dashboard = guest.get(guest.base + '/operations/inbox?view=closed').json()['items']
    assert record['event_id'] in {item['event_id'] for item in in_dashboard}


def test_a_message_sent_twice_is_answered_once(client):
    guest = Guest(client)
    record = guest.start()
    path = f'/api/v1/demo/conversations/{record["conversation_id"]}/messages'
    body = {'text': EVENING, 'message_id': str(uuid4())}
    with ThreadPoolExecutor(2) as pool:
        answers = [reply.json() for reply in pool.map(lambda _: guest.post(path, body), range(2))]
    assert sorted(item['decision'] for item in answers) == ['CONTINUE', 'DUPLICATE']
    again = guest.post(path, body).json()
    assert again['decision'] == 'DUPLICATE' and again['reply'] is None
    assert [m['actor'] for m in again['case']['messages']] == ['agent', 'customer', 'agent']
    # The same browser ID in another guest's chat is another message.
    other = Guest(client)
    theirs = other.start()
    assert other.post(f'/api/v1/demo/conversations/{theirs["conversation_id"]}/messages', body).json()['decision'] == 'CONTINUE'
    assert other.post(path, body).status_code == 404


def test_a_yes_to_an_offer_that_was_replaced_confirms_nothing(client):
    guest = Guest(client)
    record = guest.start()
    path = f'/api/v1/demo/conversations/{record["conversation_id"]}/messages'
    old = guest.post(path, {'text': EVENING}).json()['case']['proposal']
    new = guest.post(path, {'text': MORNING}).json()['case']['proposal']
    assert old['id'] != new['id'] and new['details']['slot'] == 'morning'
    for seen in (old['id'], None):
        stale = guest.post(path, {'text': 'yes', 'proposal_id': seen}).json()
        assert not stale['verified'] and stale['case']['simulated_courier']['changes_received'] == 0
        assert 'morning' in stale['reply'] and stale['case']['proposal']['confirmation'] == 'pending'
    assert guest.post(path, {'text': 'yes', 'proposal_id': new['id']}).json()['verified']


def test_words_written_during_a_takeover_do_not_replace_earlier_ones(client):
    guest = Guest(client)
    record = guest.start()
    guest.say(record['conversation_id'], EVENING)
    ownership = f'{guest.base}/conversations/{record["conversation_id"]}/ownership/'
    guest.post(ownership + 'takeover', {'reason': 'operator_review'})
    for words in ('Is anyone there?', 'Hello?'):
        messages = guest.say(record['conversation_id'], words).json()['case']['messages']
    assert [m['text'] for m in messages if m['actor'] == 'customer'] == [EVENING, 'Is anyone there?', 'Hello?']
    assert [m['actor'] for m in messages][-4:] == ['agent', 'customer', 'agent', 'customer']  # Told once that a person is replying.


# The administrator's test on the Dellivery sandbox

@pytest.mark.parametrize('language,ask,yes', [
    ('en', EVENING, 'yes'), ('hi', 'आज शाम को भेज दीजिए' if day_word() == 'today' else 'कल शाम को भेज दीजिए', 'हाँ'),
    ('hinglish', f'{"Aaj" if day_word() == "today" else "Kal"} shaam ko bhej do', 'haan'),
    ('ta', 'இன்று மாலை அனுப்புங்கள்' if day_word() == 'today' else 'நாளை மாலை அனுப்புங்கள்', 'ஆம்')])
def test_an_admin_can_recover_a_sandbox_parcel_in_the_web_chat(client, world, language, ask, yes):
    chat = SandboxChat(client, world, language)
    first = chat.view()
    assert first['test'] and first['courier'] == 'sandbox' and first['language'] == language and len(first['history']) == 1
    assert not world.writes
    chat.say(ask)
    assert chat.view()['offer'] and not world.writes
    done = chat.say(yes)
    assert done['verified'] and [(sent, awb) for sent, awb, *_ in world.writes] == [('reattempt', chat.link.awb)]
    view, case = chat.view(), chat.case()
    assert view['operation'] == 'verified' and view['state'] == case['state'] == 'RESOLVED'
    assert [item['text'] for item in view['history'] if item['actor'] == 'customer'] == [ask, yes]
    assert case['web_test'] and case['courier'] == 'sandbox' and case['simulated_courier'] is None
    assert {'web_test_created', 'proposal_created', 'tms_operation'} <= {event['type'] for event in case['timeline']}


def test_only_an_admin_of_the_linked_workspace_can_open_a_sandbox_chat(client, world, monkeypatch):
    path = f'/api/v1/tenants/{world.tenant}/web-tests'
    guest = Guest(client)
    for headers in (world.operator, world.stranger, guest.headers):
        assert client.post(path, headers=headers, json={}).status_code == 403
    assert guest.post(guest.base + '/web-tests', {}).status_code == 403
    assert client.post(path, json={}).status_code in {401, 403}
    chat, other = SandboxChat(client, world), SandboxChat(client, world)
    assert client.get(chat.url, headers=other.headers).status_code == 404  # A link opens one conversation only.
    assert client.post(chat.url + '/messages', headers=other.headers, json={'text': 'STOP'}).status_code == 404
    monkeypatch.setattr(settings(), 'tms_tenant_id', str(uuid4()))
    assert client.post(path, headers=world.admin, json={}).status_code == 409
    assert not world.writes


def test_a_sandbox_that_makes_no_parcel_is_reported(client, world, monkeypatch):
    monkeypatch.setattr(world, 'dellivery', lambda _: httpx.Response(401, json={}))
    response = client.post(f'/api/v1/tenants/{world.tenant}/web-tests', headers=world.admin, json={})
    assert response.status_code == 503


def test_sandbox_chats_stay_out_of_every_operational_number(client, world):
    base = f'/api/v1/tenants/{world.tenant}/operations/'
    read = lambda path: client.get(base + path, headers=world.admin).json()
    numbers = lambda: ({k: v for k, v in read('analytics').items() if k != 'generated_at'}, read('overview'),
                       read('queue')['total'], read('activity'), read('brands')[0]['shipments'])
    before = numbers()
    chat = SandboxChat(client, world)
    chat.say(EVENING)
    assert chat.say('yes')['verified']
    assert numbers() == before
    assert {i['event_id']: i for i in read('inbox')['items']}[chat.link.event_id]['channel'] == 'web_test'


def test_a_sandbox_chat_repeats_nothing_and_keeps_no_long_number(client, world):
    chat = SandboxChat(client, world)
    chat.say(EVENING)
    offer = chat.view()['proposal_id']
    message = str(uuid4())
    assert chat.say('yes', proposal_id=offer, message_id=message)['verified']
    assert chat.say('yes', proposal_id=offer, message_id=message)['decision'] == 'DUPLICATE'
    chat.say('call me on +91 98765 43210')
    assert len(world.writes) == 1 and '43210' not in str(chat.view()) + str(chat.case())


def test_a_second_yes_while_the_courier_is_unclear_reads_and_never_sends_again(client, world):
    chat = SandboxChat(client, world)
    chat.say(EVENING)
    world.on_write = lambda _: (True, httpx.Response(504, json={}))
    first = chat.say('yes')
    second = chat.say('yes')
    assert second['verified'] or second['reply'] == first['reply']
    assert len({key for *_, key in world.writes}) == 1 and chat.view()['operation'] in {'observed_match', 'verified', 'uncertain'}


def test_a_real_customers_words_are_still_not_kept(client, world):
    event = world.episode.event
    attempt = client.post(f'/api/v1/tenants/{world.tenant}/recovery/{event}/reattempt', headers=world.admin,
                          json={'date': offered_day(), 'slot': 'evening'}).json()
    url, headers = f'/api/v1/customer/recovery/{attempt["conversation_id"]}', {'Authorization': 'Bearer ' + attempt['customer_token']}
    client.post(url + '/messages', headers=headers, json={'text': 'a private remark', 'proposal_id': attempt['proposal_id']})
    view = client.get(url, headers=headers).json()
    assert not view['test'] and 'private remark' not in str(view)


def offered_day():
    return (datetime.now(INDIA_TIME).date() + timedelta(days=day_word() == 'tomorrow')).isoformat()


# One conversation, every channel

class Channel:
    def __init__(self, name, client, monkeypatch, reason='CUSTOMER_NOT_REACHABLE'):
        self.name = name
        if name == 'guest':
            guest = Guest(client)
            scenario = 'wrong_address' if reason == 'ADDRESS_ISSUE' else 'unreachable'
            self.conversation = guest.start(scenario)['conversation_id']
            self.say = lambda words: guest.say(self.conversation, words)
            self.owner = lambda action: guest.post(f'{guest.base}/conversations/{self.conversation}/ownership/{action}', {})
            return
        if name == 'voice':
            self.world, phone = answer_call(monkeypatch, client, reason=reason)
            self.conversation, self.say = self.world.episode.conversation, phone.say
        elif name == 'telegram':
            web_chat_test.new_tests.clear()
            bot = Bot(monkeypatch, client)
            self.world, self.say = bot.world, bot.say
            bot.start(reason=reason)
            self.conversation = bot.case()['conversation_id']
        else:
            self.world = Courier(monkeypatch)
            web_chat_test.new_tests.clear()
            chat = SandboxChat(client, self.world, reason=reason)
            self.conversation, self.say = chat.conversation, chat.say
        self.owner = lambda action: client.post(f'/api/v1/tenants/{self.world.tenant}/conversations/{self.conversation}/ownership/{action}',
                                                headers=self.world.admin, json={})

    def facts(self):
        with SessionLocal() as db:
            row = db.get(Conversation, self.conversation)
            offers = [(p.action, p.confirmation_status, p.payload) for p in db.scalars(select(Proposal).where(
                Proposal.conversation_id == row.id).order_by(Proposal.revision))]
            channels = set(db.scalars(select(Message.channel).where(Message.conversation_id == row.id, Message.actor == 'customer')))
            return SimpleNamespace(state=row.state, owner=row.owner, language=row.language, offers=offers, channels=channels)


CHANNELS = ('guest', 'web', 'telegram', 'voice')
channels = pytest.mark.parametrize('name', CHANNELS)


@channels
def test_a_correction_replaces_the_offer_on_every_channel(name, client, monkeypatch):
    chat = Channel(name, client, monkeypatch)
    chat.say(EVENING)
    chat.say(MORNING)
    facts = chat.facts()
    assert [(action, status, payload['slot']) for action, status, payload in facts.offers] == [
        ('reattempt', 'superseded', 'evening'), ('reattempt', 'pending', 'morning')]
    assert facts.state == 'AWAITING_CONFIRMATION' and facts.channels == {{'guest': 'chat', 'web': 'chat'}.get(name, name)}


@channels
def test_a_rejection_withdraws_the_offer_on_every_channel(name, client, monkeypatch):
    chat = Channel(name, client, monkeypatch)
    chat.say(EVENING)
    chat.say('no')
    facts = chat.facts()
    assert facts.state == 'COLLECTING' and [status for _, status, _ in facts.offers] == ['superseded']
    chat.say('yes')
    assert [status for _, status, _ in chat.facts().offers] == ['superseded']


@channels
def test_a_language_switch_is_followed_on_every_channel(name, client, monkeypatch):
    chat = Channel(name, client, monkeypatch)
    chat.say(EVENING)
    chat.say('नहीं, सुबह भेजिए')
    facts = chat.facts()
    assert facts.language == 'hi' and facts.offers[-1][1] == 'pending' and facts.offers[-1][2]['slot'] == 'morning'


@channels
def test_stop_ends_contact_on_every_channel(name, client, monkeypatch):
    chat = Channel(name, client, monkeypatch)
    chat.say(EVENING)
    chat.say('STOP')
    facts = chat.facts()
    assert facts.state == 'OPTED_OUT' and not any(status == 'confirmed' for _, status, _ in facts.offers)
    if name != 'guest':
        assert [write[0] for write in chat.world.writes] == ['opt-out']


@channels
def test_a_takeover_stops_automation_on_every_channel(name, client, monkeypatch):
    chat = Channel(name, client, monkeypatch)
    chat.say(EVENING)
    assert chat.owner('takeover').status_code == 200
    chat.say('yes')
    facts = chat.facts()
    assert (facts.owner, facts.state) == ('HUMAN', 'HUMAN_OWNED') and [status for _, status, _ in facts.offers] == ['superseded']
    if name != 'guest':
        assert not chat.world.writes


@channels
def test_an_address_correction_is_offered_the_same_way_on_every_channel(name, client, monkeypatch):
    chat = Channel(name, client, monkeypatch, reason='ADDRESS_ISSUE')
    chat.say('Address is wrong. It is Plot 4, Nehru Colony, near Metro Station, Delhi, pincode 110006')
    action, status, payload = chat.facts().offers[-1]
    assert (action, status) == ('address', 'pending') and payload['desired']['pincode'] == '110006'
    assert 'Plot 4' in payload['desired']['line1']
