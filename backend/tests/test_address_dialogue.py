"""Addresses given, corrected and refused over several messages, mostly through the Telegram webhook."""
import json
import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app import evaluator
from app.address_dialogue import advance, compose, empty_draft, has_moved, read_turn
from app.config import settings
from app.db import SessionLocal, engine
from app.evaluator_actions import address_turn, validated_payload
from app.models import Proposal, TelegramLink
from app.nvidia import NvidiaProvider
from app.tms import Gateway
from test_telegram import Bot, bot, client, updates  # noqa: F401
from voice_fixtures import Budget

postgres = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                              reason='requires explicitly enabled isolated PostgreSQL')
SHOWN = {'line1': '108, Civil Lines', 'landmark': 'City Bank', 'city': 'Mumbai', 'pincode': '400013'}
OLD = {'line1': '108, Civil Lines', 'landmark': '', 'city': 'Mumbai', 'pincode': '400013'}
YES = {'en': 'yes', 'hi': 'हाँ', 'hinglish': 'haan', 'ta': 'ஆம்'}


# Reading one message

@pytest.mark.parametrize('text', [
    'I have moved', "I've recently shifted", 'We have shifted to another place', "I don't live there anymore", 'That is my old address',
    'My address has changed', 'My new address is 4 Hill Road', 'main shift ho gaya hoon', 'Ghar badal liya hai', 'ab wahan nahi rehta',
    'mera naya pata likho', 'मैं शिफ्ट हो गया हूँ', 'हमने घर बदल लिया है', 'नया पता लिखिए', 'पूरा पता गलत है', 'अब वहाँ नहीं रहता',
    'நான் வீடு மாறிவிட்டேன்', 'புதிய முகவரி இது', 'veedu maaritten',
])
def test_a_move_is_recognised(text):
    assert has_moved(text)


@pytest.mark.parametrize('text', [
    'I have not moved', 'The parcel has moved to Pune', 'Deliver to the old address', 'purana address hi sahi hai', 'The city is wrong',
    'Pincode is wrong, it should be 411014', 'मेरा पता गलत है', 'main shift nahi hua', 'Do not change my address', 'If I have moved, what then?',
    'முகவரி தவறு',
])
def test_a_partial_correction_or_other_talk_is_not_a_move(text):
    assert not has_moved(text)


@pytest.mark.parametrize('text,given,rejected', [
    ('Not Mumbai, Alwar', {'city': 'Alwar'}, {'city': 'Mumbai'}), ('Alwar, not Mumbai', {'city': 'Alwar'}, {'city': 'Mumbai'}),
    ('Mumbai is wrong, it is Alwar', {'city': 'Alwar'}, {'city': 'Mumbai'}),
    ('instead of Mumbai it should be Alwar', {'city': 'Alwar'}, {'city': 'Mumbai'}),
    ('मुंबई नहीं, अलवर है', {'city': 'अलवर'}, {'city': 'मुंबई'}), ('मुंबई की जगह अलवर', {'city': 'अलवर'}, {'city': 'मुंबई'}),
    ('Mumbai nahi hai, Alwar hai', {'city': 'Alwar'}, {'city': 'Mumbai'}), ('Mumbai galat hai, Alwar', {'city': 'Alwar'}, {'city': 'Mumbai'}),
    ('மும்பை இல்லை, திண்டுக்கல்', {'city': 'திண்டுக்கல்'}, {'city': 'மும்பை'}), ('Mumbai illa, Dindigul', {'city': 'Dindigul'}, {'city': 'Mumbai'}),
    ('PIN is not 400013, it is 301001', {'pincode': '301001'}, {'pincode': '400013'}),
    ('400013 नहीं, 301001', {'pincode': '301001'}, {'pincode': '400013'}), ('400013 இல்லை, 624001', {'pincode': '624001'}, {'pincode': '400013'}),
    ('400013 should be 301001', {'pincode': '301001'}, {}), ('The city is wrong', {}, {'city': ''}), ('पिन गलत है', {}, {'pincode': ''}),
    ('Civil Lines nahi, Station Road', {'line1': 'Station Road'}, {'line1': 'Civil Lines'}), ('No, Mumbai', {}, {'city': 'Mumbai'}),
    ('My city is Alwar not Mumbai and pin is 301001', {'city': 'Alwar', 'pincode': '301001'}, {'city': 'Mumbai'}),
    ('Not Mumbai Alwar 301001', {'city': 'Alwar', 'pincode': '301001'}, {'city': 'Mumbai'}), ('Mumbai is right', {}, {}),
    ('landmark is Axis Bank not City Bank', {'landmark': 'Axis Bank'}, {'landmark': 'City Bank'}), ('street is College Road', {'line1': 'College Road'}, {}),
    ('No, Civil Lines 110 not 108', {'line1': '110, Civil Lines'}, {'line1': '108'}),
    ('I live in Alwar now', {'city': 'Alwar'}, {}), ('अब मैं अलवर में रहता हूँ', {'city': 'अलवर'}, {}),
    ('Alwar, Rajasthan 301001', {'city': 'Alwar', 'region': 'Rajasthan', 'pincode': '301001'}, {}),
])
def test_corrections_and_negations_name_the_right_part(text, given, rejected):
    turn = read_turn(text, known=SHOWN)
    assert (turn.given, turn.rejected) == (given, rejected)


@pytest.mark.parametrize('text', ['Ok maybe', 'why do you need it?', 'I told you already', 'maybe later', 'ok thanks', 'yes', 'क्यों चाहिए', 'ஏன் வேண்டும்'])
def test_other_talk_never_becomes_part_of_an_address(text):
    turn = read_turn(text, known=OLD, missing=('line1', 'city', 'pincode'))
    assert not turn.given and not turn.rejected


def test_old_details_fill_gaps_only_in_a_partial_correction():
    partial = advance(empty_draft(), address_turn('Landmark is City Bank'))
    assert compose(partial, OLD) == OLD | {'landmark': 'City Bank'}
    moved = advance(empty_draft(), address_turn('I have moved. Landmark is City Bank'))
    assert compose(moved, OLD) == {'line1': '', 'landmark': 'City Bank', 'city': '', 'pincode': ''}
    city = advance(empty_draft(), address_turn('Not Mumbai, Alwar, my address is wrong'))
    assert compose(city, OLD) == OLD | {'city': 'Alwar', 'pincode': ''}  # The old PIN code belongs to the old city.


def test_ruling_out_the_old_city_again_keeps_the_new_one():
    draft = advance(advance(empty_draft(), read_turn('मुंबई नहीं, अलवर, 301001', known=OLD)), read_turn('मुंबई नहीं है', known=OLD))
    assert draft['given'] == {'city': 'अलवर', 'pincode': '301001'}
    draft = advance(draft, read_turn('अलवर नहीं', known=OLD))
    assert 'city' not in draft['given']


def test_an_offer_saved_before_drafts_existed_can_still_be_corrected_and_validated():
    saved = Proposal(action='address', confirmation_status='pending', payload={'before': OLD, 'desired': OLD | {'landmark': 'Bank'}})
    assert validated_payload('address', saved.payload)['desired'] == saved.payload['desired']
    draft = advance(evaluator.draft_of(saved), address_turn('Not Mumbai, Alwar, 301001', proposal=saved))
    assert compose(draft, OLD) == {'line1': OLD['line1'], 'landmark': 'Bank', 'city': 'Alwar', 'pincode': '301001'}


# Whole conversations on Telegram

def begin(bot, language='hi', unserviceable=(), monkeypatch=None):
    link = bot.start(language=language, reason='ADDRESS_ISSUE')
    bot.world.courier[link.awb] = {'awb': link.awb, 'status': 'open', 'next_attempt': None, 'payment_mode': 'COD', 'address': dict(OLD)}
    bot.pins, real = [], bot.world.dellivery

    def courier(request):
        if 'pincodes' in request.url.path:
            pin = request.url.path.rsplit('/', 1)[1]
            bot.pins.append(pin)
            return httpx.Response(200, json={'pincode': pin, 'valid': True, 'serviceable': pin not in unserviceable})
        return real(request)

    if monkeypatch:
        monkeypatch.setattr(evaluator, 'gateway_for', lambda key: Gateway(key, Budget(), transport=httpx.MockTransport(courier)))
    return link


def offers(bot):
    with SessionLocal() as db:
        conversation = db.scalar(select(TelegramLink.conversation_id).where(TelegramLink.tenant_id == bot.world.tenant))
        return [(row.confirmation_status, row.payload.get('desired')) for row in db.scalars(
            select(Proposal).where(Proposal.conversation_id == conversation).order_by(Proposal.revision))]


def written(bot):
    return [write[2] for write in bot.world.writes]


@postgres
def test_the_reported_hindi_conversation(bot):
    begin(bot)
    first = bot.say('मैं पुराने पते से शिफ्ट हो चुका हूँ। नया पता: स्टेशन रोड, कमला मेडिकल स्टोर के बगल में, एसबीआई बैंक के सामने।')
    assert 'शहर' in first and 'पिन कोड' in first
    replies = [first, bot.say('मुंबई नहीं, हिंडौन सिटी, करौली, राजस्थान, 322230 है।'), bot.say('नहीं, मुंबई नहीं है। हिंडौन सिटी है।')]
    for reply in replies:
        assert not any(old in reply for old in ('Civil Lines', 'Mumbai', '400013', '108')), reply
    for part in ('स्टेशन रोड', 'कमला मेडिकल स्टोर के बगल में', 'एसबीआई बैंक के सामने', 'हिंडौन सिटी', 'करौली', 'राजस्थान', '322230'):
        assert part in replies[1] and part in replies[2]
    assert not bot.world.writes
    bot.say('हाँ')
    assert written(bot) == [{'line1': 'स्टेशन रोड', 'landmark': 'कमला मेडिकल स्टोर के बगल में, एसबीआई बैंक के सामने',
                             'city': 'हिंडौन सिटी, करौली, राजस्थान', 'pincode': '322230'}]


MOVES = [
    ('en', ['I have moved. My new address is Temple Road, next to Asha Pharmacy', 'Not Mumbai, Alwar, Rajasthan', '301001'],
     ('Temple Road', 'next to Asha Pharmacy', 'Alwar, Rajasthan', '301001')),
    ('hi', ['मैंने घर बदल लिया है', 'मकान 7, गांधी मार्ग', 'अलवर', '301001'], ('मकान 7, गांधी मार्ग', '', 'अलवर', '301001')),
    ('hinglish', ['Main shift ho gaya hoon. Naya address: Temple Road, Asha Pharmacy ke samne', 'Mumbai nahi, Alwar', 'pin 301001 hai'],
     ('Temple Road', 'Asha Pharmacy ke samne', 'Alwar', '301001')),
    ('ta', ['நான் வீடு மாறிவிட்டேன். புதிய முகவரி: கோவில் தெரு, ஆஷா மருந்தகம் எதிரில்', 'மும்பை இல்லை, திண்டுக்கல், தமிழ்நாடு', '624001'],
     ('கோவில் தெரு', 'ஆஷா மருந்தகம் எதிரில்', 'திண்டுக்கல், தமிழ்நாடு', '624001')),
    ('hinglish', ['bhaiya maine ghar change kar liya hai, ab Alwar me rehta hu', 'House 12, Shivaji Park, 301001'],
     ('House 12, Shivaji Park', '', 'Alwar', '301001')),
    ('hi', ['यह पुराना पता है', 'मकान नंबर 45, सुभाष चौक, भरतपुर 321001', 'भरतपुर नहीं, अलवर, 301001'],
     ('मकान नंबर 45, सुभाष चौक', '', 'अलवर', '301001')),
    ('hi', ['मैं अब इस पते पर नहीं रहता', 'गली नंबर 3, इंदिरा कॉलोनी, अलवर', '301001'],
     ('गली नंबर 3, इंदिरा कॉलोनी', '', 'अलवर', '301001')),
    ('en', ["We've relocated", "It's 5th floor, Lotus Heights, Mall Road", 'Shimla', '171001'],
     ('5th floor, Lotus Heights, Mall Road', '', 'Shimla', '171001')),
]


@postgres
@pytest.mark.parametrize('language,turns,address', MOVES)
def test_a_new_address_is_collected_over_several_messages(bot, language, turns, address):
    begin(bot, language)
    replies = [bot.say(turn) for turn in turns]
    for reply in replies:
        assert not any(old in reply for old in ('Civil Lines', 'Mumbai', '400013')), reply
    assert [status for status, _ in offers(bot)][:-1] == ['superseded'] * (len(turns) - 1)
    assert offers(bot)[-1] == ('pending', dict(zip(OLD, address)))
    bot.say(YES[language])
    assert written(bot) == [dict(zip(OLD, address))]


@postgres
def test_yes_before_the_new_address_is_complete_changes_nothing(bot):
    begin(bot, 'en')
    bot.say('I have moved to Temple Road')
    assert 'city' in bot.say('yes') and not bot.world.writes


@postgres
@pytest.mark.parametrize('language,turns,change', [
    ('en', ['My address is wrong, landmark is City Bank'], {'landmark': 'City Bank'}),
    ('en', ['Pincode is wrong, it should be 400014'], {'pincode': '400014'}),
    ('hi', ['मेरा पिन कोड गलत है, 400014 है'], {'pincode': '400014'}),
    ('hinglish', ['Mera address galat hai', '400013 nahi, 400014'], {'pincode': '400014'}),
    ('ta', ['முகவரி தவறு', '400013 இல்லை, 400014'], {'pincode': '400014'}),
])
def test_a_partial_correction_keeps_the_rest_of_the_address(bot, language, turns, change):
    begin(bot, language)
    for turn in turns:
        bot.say(turn)
    bot.say(YES[language])
    assert written(bot) == [OLD | change]


@postgres
@pytest.mark.parametrize('language,first,wrong_city,right_city,wrong_pin', [
    ('en', 'My new address is 7 Temple Road, Alwar, 301001', 'Not Alwar, Bharatpur', 'Bharatpur', 'PIN is not 301001, it is 321001'),
    ('hi', 'नया पता: 7 गांधी मार्ग, अलवर, 301001', 'अलवर नहीं, भरतपुर है', 'भरतपुर', '301001 नहीं, 321001 है'),
    ('hinglish', 'Naya address: 7 Temple Road, Alwar, 301001', 'Alwar nahi, Bharatpur hai', 'Bharatpur', '301001 nahi, 321001 hai'),
    ('ta', 'புதிய முகவரி: 7 கோவில் தெரு, திண்டுக்கல், 301001', 'திண்டுக்கல் இல்லை, பழனி', 'பழனி', '301001 இல்லை, 321001'),
])
def test_city_and_pin_corrections_replace_the_offer(bot, monkeypatch, language, first, wrong_city, right_city, wrong_pin):
    begin(bot, language, monkeypatch=monkeypatch)
    assert '301001' in bot.say(first)
    assert right_city in bot.say(wrong_city)
    last = bot.say(wrong_pin)
    assert right_city in last and '321001' in last and '301001' not in last
    assert bot.pins == ['301001', '301001', '321001']  # Every offer asks the courier again.
    assert [status for status, _ in offers(bot)] == ['superseded', 'superseded', 'pending'] and not bot.world.writes
    bot.say(YES[language])
    assert [(item['city'], item['pincode']) for item in written(bot)] == [(right_city, '321001')]
    assert bot.pins[-1] == '321001' and len(bot.pins) == 4


@postgres
@pytest.mark.parametrize('language,noes', [
    ('en', ['No', "No, that's wrong", 'I told you already it is not that']), ('hi', ['नहीं', 'गलत है', 'यह मेरा पता नहीं है']),
    ('hinglish', ['nahi', 'galat hai', 'yeh mera address nahi hai']), ('ta', ['இல்லை', 'தவறு', 'இது என் முகவரி இல்லை']),
])
def test_a_refused_address_is_never_offered_again_unchanged(bot, language, noes):
    begin(bot, language)
    offer = bot.say('Landmark is City Bank')
    assert 'Civil Lines' in offer
    for words in noes:
        reply = bot.say(words)
        assert 'Civil Lines' not in reply and '400013' not in reply, reply
    bot.say(YES[language])
    assert not bot.world.writes and 'pending' not in [status for status, _ in offers(bot)]
    assert 'City Bank' in bot.say('Pincode is 400014')  # What the customer said before the refusal is kept.
    bot.say(YES[language])
    assert written(bot) == [OLD | {'landmark': 'City Bank', 'pincode': '400014'}]


@postgres
def test_naming_only_what_is_wrong_asks_for_that_part(bot):
    begin(bot, 'en')
    bot.say('Landmark is City Bank')
    assert bot.say('The city is wrong') == 'Please send: city, six-digit PIN code.'
    assert 'Alwar' in bot.say('Alwar 301001')


@postgres
def test_a_wrong_city_can_be_the_first_thing_said(bot):
    begin(bot, 'en')
    assert bot.say('Wrong city') == 'Please send: city, six-digit PIN code.'
    assert bot.say('Alwar') == 'Please send: six-digit PIN code.'
    assert '108, Civil Lines, Alwar, 301001' in bot.say('301001')


@postgres
def test_an_unserviceable_pin_is_never_offered(bot, monkeypatch):
    begin(bot, 'en', unserviceable=('744301',), monkeypatch=monkeypatch)
    assert 'cannot deliver to that PIN' in bot.say('I have moved to 7 Temple Road, Alwar, 744301')
    bot.say('yes')
    assert not bot.world.writes and 'pending' not in [status for status, _ in offers(bot)]
    offer = bot.say('Sorry, 301001')
    assert '7 Temple Road' in offer and 'Alwar' in offer and '301001' in offer
    assert 'cannot deliver to that PIN' in bot.say('PIN is not 301001, it is 744301')
    bot.say('yes')
    assert not bot.world.writes


@postgres
def test_a_late_yes_to_a_replaced_offer_writes_nothing(bot):
    begin(bot, 'en')
    bot.say('My new address is 7 Temple Road, Alwar, 301001')
    seen = datetime.now(timezone.utc)
    bot.say('Not Alwar, Bharatpur, 321001')
    reply = bot.say('yes', date=seen - timedelta(seconds=5))  # Written while the first offer was on the screen.
    assert not bot.world.writes and 'Bharatpur' in reply
    bot.say('yes')
    assert [item['city'] for item in written(bot)] == ['Bharatpur']


@postgres
def test_a_second_yes_and_a_replayed_yes_write_once(bot):
    begin(bot, 'en')
    bot.say('My new address is 7 Temple Road, Alwar, 301001')
    same = next(updates)
    bot.say('yes', update_id=same)
    assert bot.update('yes', update_id=same).json() == {'status': 'duplicate'}
    bot.say('yes')
    bot.say('haan')
    assert len(bot.world.writes) == 1


@postgres
def test_a_replayed_message_does_not_change_the_draft_and_a_restart_keeps_it(bot):
    begin(bot, 'en')
    bot.say('I have moved to Temple Road')
    same = next(updates)
    bot.say('Alwar', update_id=same)
    before = offers(bot)
    assert bot.update('Alwar', update_id=same).json() == {'status': 'duplicate'}
    assert offers(bot) == before
    engine.dispose()  # Nothing lives in memory between messages.
    offer = bot.say('301001')
    assert all(part in offer for part in ('Temple Road', 'Alwar', '301001'))


@postgres
def test_a_courier_outage_does_not_lose_what_the_customer_said(bot, monkeypatch):
    begin(bot, 'en')
    working = evaluator.gateway_for
    monkeypatch.setattr(evaluator, 'gateway_for', lambda key: Gateway(key, Budget(), transport=httpx.MockTransport(
        lambda _: httpx.Response(503, json={})), jitter=lambda *_: 0))
    assert 'unavailable' in bot.say('I have moved to 7 Temple Road, Alwar')
    monkeypatch.setattr(evaluator, 'gateway_for', working)
    offer = bot.say('301001')
    assert '7 Temple Road, Alwar, 301001' in offer


@postgres
def test_a_move_with_a_delivery_day_settles_the_address_first(bot):
    begin(bot, 'en')
    assert "won’t use the old address" in bot.say('I have moved to Alwar, please deliver tomorrow')
    assert not bot.world.writes


# The model may choose the next question. It sees field names only.

@postgres
@pytest.mark.parametrize('answer,expected', [
    ('{"ask": "city"}', 'Please send: city.'), ('{"ask": "line1", "line1": "9 Invented Road"}', 'Please send: house or street address.'),
    ('{"ask": "card number"}', 'Please send: house or street address, city, six-digit PIN code.'),
    ('confirm the old address', 'Please send: house or street address, city, six-digit PIN code.')])
def test_the_model_only_picks_which_part_to_ask_about(bot, monkeypatch, answer, expected):
    begin(bot, 'en')
    sent = []

    def model(request):
        sent.append(request.content.decode())
        return httpx.Response(200, json={'choices': [{'message': {'content': answer}}]})

    monkeypatch.setattr(settings(), 'enable_nvidia_clarification', True)
    monkeypatch.setattr(settings(), 'nvidia_api_key', SecretStr('fake'))
    monkeypatch.setattr(evaluator, 'NvidiaProvider', lambda *_: NvidiaProvider('fake', 'test', transport=httpx.MockTransport(model)))
    bot.say('I have moved')
    assert not sent  # The rules already know what to ask.
    reply = bot.say('well it is kind of behind where the canary used to be you see')
    assert reply.endswith(expected) and 'Invented' not in reply
    assert len(sent) == 1 and 'canary' not in sent[0] and 'Civil' not in sent[0]
    assert set(json.loads(json.loads(sent[0])['messages'][1]['content'])) == {
        'language', 'parts_allowed', 'parts_given', 'message_has_digits', 'message_words'}
    bot.say('yes')
    assert not bot.world.writes
