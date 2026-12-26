"""Authored phrasing that is not in the pilot pack, replayed through the evaluator routes and a courier double."""
import json
import os
from datetime import date, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import evaluator
from app import recovery, tms_writes
from app.config import settings
from app.db import engine
from app.main import app
from app.recovery import INDIA_TIME
from app.recovery_intent import Intent, interpret, is_explicit_refusal
from app.recovery_language import is_agreement, is_contact_stop, is_rejection, resolve_day
from app.recovery_policy import TurnDecision, decide_turn
from app.tms import Gateway

WEDNESDAY = datetime(2026, 12, 23, 12, tzinfo=INDIA_TIME)


@pytest.mark.parametrize('text', [
    'Yes please', 'Yeah, that works', 'ok, please confirm', 'Sure, go ahead', 'Perfect, thank you', 'Yes. That is correct.',
    "Yes, that's fine", 'Confirmed', 'Looks good, thanks', 'haan ji theek hai', 'Haan bhaiya, kar do', 'ji haan', 'Theek hai',
    'bilkul sahi', 'जी हाँ, ठीक है', 'हाँ, कर दीजिए', 'ठीक है', 'हां जी बिल्कुल', 'ஆமாம், சரி', 'சரி, நன்றி', 'ஆம், உறுதி செய்யுங்கள்',
])
def test_natural_agreement_is_recognised(text):
    assert is_agreement(text)


@pytest.mark.parametrize('text', [
    'ok', 'okay', 'Yes, but tomorrow evening', 'yes if it is free', 'yes, change the address', 'yes?', 'Is it confirmed?',
    'yes and give me a discount', 'haan lekin kal', 'haan par shaam ko', 'हाँ, लेकिन शाम को', 'ஆம், ஆனால் மாலை', 'not correct',
    'no', 'maybe yes', 'yes tomorrow', 'I will confirm later', 'yes yes yes ' * 8, 'thanks', 'confirm nahi hai', 'who confirmed this',
    'yes send the link',
])
def test_conditional_or_unclear_replies_do_not_agree(text):
    assert not is_agreement(text)


def test_returning_a_parcel_needs_a_clear_yes():
    for text in ('theek hai', 'ठीक है', 'சரி', 'sure', 'done'):
        assert not is_agreement(text, 'rto')
    for text in ('Yes, return it', 'haan cancel kar do', 'हाँ, वापस ले जाइए', 'ஆம், திருப்பி அனுப்புங்கள்', 'yes'):
        assert is_agreement(text, 'rto')
    assert is_agreement('Yes, send me the link', 'payment-mode')
    assert is_agreement('yes, address is correct', 'address')


@pytest.mark.parametrize('text', [
    'stop', 'Please stop.', 'STOP', 'Enough. STOP.', 'stop messaging me', 'Please stop sending me these messages',
    "Don't text me again please", 'do not contact me', 'unsubscribe me', 'opt out', 'no more messages', "please don't call me",
    'message mat bhejo', 'mujhe msg mat karo', 'message band karo', 'call mat karo', 'मुझे मैसेज मत भेजिए', 'मैसेज भेजना बंद करो',
    'संपर्क मत करो', 'செய்தி அனுப்பாதீர்கள்', 'மெசேஜ் அனுப்புவதை நிறுத்துங்கள்',
])
def test_contact_opt_out_is_recognised(text):
    assert is_contact_stop(text)
    assert decide_turn(text, state='CONTACTED', current_revision=0, presented_revision=None) == TurnDecision.STOP_CONTACT


@pytest.mark.parametrize('text', [
    'Stop the delivery', 'STOP THE DELIVERY', 'stop at the gate and call me', "Don't call me before 5 pm, deliver tomorrow evening",
    'The driver did not call me', 'You never call me before coming', 'I did not get any message', 'driver should stop and contact me',
    'my bus stop is near the house', 'डिलीवरी मत रोको', 'मुझे कोई मैसेज नहीं मिला', 'phone band tha',
])
def test_delivery_talk_is_not_an_opt_out(text):
    assert not is_contact_stop(text)


@pytest.mark.parametrize('text,day,slot', [
    ('Can you deliver it tomorrow evening?', 1, 'evening'), ('Tomorrow after 6 pm', 1, 'evening'),
    ('please come today by 11 am', 0, 'morning'), ('Not tomorrow, day after tomorrow morning', 2, 'morning'),
    ("I won't be home tomorrow morning. Come day after tomorrow in the evening", 2, 'evening'),
    ('I was out yesterday evening, please deliver tomorrow morning', 1, 'morning'), ('in 2 days, afternoon', 2, 'afternoon'),
    ('3 days later in the morning', 3, 'morning'), ('kal subah aana', 1, 'morning'), ('Kal shaam 6 baje ke baad aa sakte ho', 1, 'evening'),
    ('Kal aaya tha tab main ghar pe nahi tha, parso subah aana', 2, 'morning'), ('aaj raat ko bhej do', 0, 'evening'),
    ('कल सुबह भेजिए', 1, 'morning'), ('मैं घर पर नहीं था, परसों शाम को आइए', 2, 'evening'), ('कल शाम ५ बजे के बाद', 1, 'evening'),
    ('நாளை மாலையில் வாருங்கள்', 1, 'evening'), ('நாளைக்கு காலையில் அனுப்புங்கள்', 1, 'morning'),
    ('நாளை மறுநாள் மதியம்', 2, 'afternoon'), ('tonight please', 0, 'evening'), ('tmrw afternoon works for me', 1, 'afternoon'),
])
def test_delivery_times_in_everyday_words(text, day, slot):
    result = interpret(text)
    assert (result.primary, result.day_offset, result.slot, result.needs_clarification) == (Intent.REATTEMPT, day, slot, False)


@pytest.mark.parametrize('text,expected', [
    ('Friday morning', date(2026, 12, 25)), ('on Saturday evening please', date(2026, 12, 26)),
    ('शनिवार सुबह', date(2026, 12, 26)), ('வெள்ளிக்கிழமை காலை', date(2026, 12, 25)), ('shukravar shaam ko', date(2026, 12, 25)),
    ('25 December morning', date(2026, 12, 25)), ('Dec 26th evening', date(2026, 12, 26)), ('on the 26th afternoon', date(2026, 12, 26)),
    ('26/12 morning', date(2026, 12, 26)), ('Monday morning', date(2026, 12, 28)),
])
def test_named_days_and_dates_resolve_in_india_time(text, expected):
    result = interpret(text)
    assert result.primary == Intent.REATTEMPT and result.slot
    assert resolve_day(WEDNESDAY.date(), weekday=result.weekday, day_month=result.day_month) == expected


@pytest.mark.parametrize('text', [
    "I don't want it", 'I do not need this order anymore', 'please cancel my order', 'Cancel it', 'Send it back please', 'not interested',
    'I never ordered this', "I didn't order this", 'nahi chahiye mujhe', 'order cancel kar do', 'wapas bhej do', 'maine order nahi kiya',
    'मुझे नहीं चाहिए', 'ऑर्डर रद्द कर दीजिए', 'इसे वापस ले जाइए', 'எனக்கு இந்த பார்சல் வேண்டாம்', 'ஆர்டரை ரத்து செய்யுங்கள்', 'திருப்பி அனுப்புங்கள்',
])
def test_refusals_in_everyday_words(text):
    assert is_explicit_refusal(text)


@pytest.mark.parametrize('text', [
    "Don't cancel it", 'cancel mat karo', 'रद्द मत कीजिए', 'Why was my order cancelled?', "I don't want it today, bring it tomorrow",
    "I don't want to pay cash, can I use UPI", 'I want my order', 'Cancel nahi karna, mujhe order chahiye', 'aaj nahi chahiye, kal bhejna',
    "I don't want it if it costs more", 'discount nahi chahiye, bas kal bhej do',
])
def test_other_requests_are_not_refusals(text):
    assert not is_explicit_refusal(text)


@pytest.mark.parametrize('text', ['No', "No, that's wrong", 'nahi', 'galat hai', 'नहीं', 'இல்லை', 'nope'])
def test_plain_no_is_a_rejection(text):
    assert is_rejection(text) and not is_agreement(text)


def test_every_customer_message_exists_in_all_four_languages():
    from app.recovery_copy import LOCAL_OPENINGS, OPENINGS, OUTCOMES
    for kind, variants in OUTCOMES.items():
        assert set(variants) == {'en', 'hi', 'hinglish', 'ta'}, kind
    for language in ('hi', 'hinglish', 'ta'):
        assert set(LOCAL_OPENINGS[language]) == set(OPENINGS)


# End to end

postgres = pytest.mark.skipif(os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql',
                              reason='requires explicitly enabled isolated PostgreSQL')


class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        return WEDNESDAY.astimezone(tz)


class Courier:
    def __init__(self, monkeypatch, reason='CUSTOMER_NOT_REACHABLE', unserviceable=(), language=None):
        self.awb, self.key, self.writes = uuid4().hex, 'key-' + uuid4().hex, []
        self.unserviceable, self.reason, self.language = unserviceable, reason, language
        self.state = {'awb': self.awb, 'status': 'NDR', 'next_attempt': None, 'payment_mode': 'COD', 'opted_out': False,
                      'address': {'line1': '1 Old Road', 'city': 'Pune', 'pincode': '411001'}}
        config = settings()
        monkeypatch.setattr(config, 'enable_eval_api', True)
        monkeypatch.setattr(config, 'eval_credential_key', type(config.eval_credential_key)(Fernet.generate_key().decode()))
        monkeypatch.setattr(evaluator, 'datetime', Clock)
        monkeypatch.setattr(recovery, 'datetime', Clock)
        monkeypatch.setattr(tms_writes, 'datetime', Clock)
        monkeypatch.setattr(evaluator, 'gateway_for', lambda key: Gateway(
            key, self, transport=httpx.MockTransport(self.handle), jitter=lambda *_: 0))

    async def acquire(self, *, bulk):
        pass

    async def cooldown(self, _):
        pass

    def handle(self, request):
        parts = request.url.path.split('/')
        if parts[2] == 'ndr':
            return httpx.Response(200, json={'page': 1, 'per_page': 50, 'total': 1, 'next_page': None, 'data': [{
                'ndr_id': self.awb, 'awb': self.awb, 'brand': 'Fixture', 'reason_code': self.reason, 'attempt_no': 1,
                'attempted_at': '2026-12-23T00:00:00Z', 'payment_mode': 'COD',
                'customer': {'name': 'Synthetic', 'phone': '+910000000000', 'preferred_language': self.language}}]})
        if parts[2] == 'pincodes':
            return httpx.Response(200, json={'pincode': parts[3], 'valid': True, 'serviceable': parts[3] not in self.unserviceable})
        if request.method == 'POST':
            body, action = json.loads(request.content), parts[4]
            self.writes.append((action, body))
            self.state.update({'reattempt': lambda: {'next_attempt': {k: body[k] for k in ('date', 'slot')}},
                               'address': lambda: {'address': body}, 'opt-out': lambda: {'opted_out': True},
                               'payment-mode': lambda: {'payment_mode': 'PREPAID_PENDING', 'payment_link': 'https://pay.example/x'},
                               'rto': lambda: {'status': 'RTO_CONFIRMED'}}[action]())
        return httpx.Response(200, json=self.state)

    def talk(self, *turns):
        with TestClient(app) as client:
            started = client.post('/api/eval/conversations', json={'awb': self.awb, 'tms_api_key': self.key})
            assert started.status_code == 200, started.text
            self.opening = started.json()['messages'][0]['text']
            replies = []
            for turn in turns:
                response = client.post(f"/api/eval/conversations/{started.json()['conversation_id']}/messages", json={'text': turn})
                assert response.status_code == 200, response.text
                replies.append(response.json()['messages'][0]['text'])
            return replies


SLOT = lambda day, slot: ('reattempt', {'date': day, 'slot': slot, 'note': 'Artioq confirmed reattempt'})


@postgres
@pytest.mark.parametrize('turns,write', [
    (['Hi, sorry I was in a meeting. Can you come tomorrow after 5pm?', 'Yes please'], SLOT('2026-12-24', 'evening')),
    (['Friday', 'morning', 'ok, please confirm'], SLOT('2026-12-25', 'morning')),
    (['tomorrow morning', 'yes, but in the evening', 'Yes, that works'], SLOT('2026-12-24', 'evening')),
    (['tomorrow morning', 'No', 'Saturday afternoon', 'Yes'], SLOT('2026-12-26', 'afternoon')),
    (['tomorrow morning', 'ok', 'yes'], SLOT('2026-12-24', 'morning')),
    (['Sunday morning', 'ok then Saturday morning', 'yes'], SLOT('2026-12-26', 'morning')),
    (['kal shaam ko bhej dena bhaiya', 'haan theek hai'], SLOT('2026-12-24', 'evening')),
    (['any time tomorrow before noon is good', 'yes'], SLOT('2026-12-24', 'morning')),
    (['kal dopahar se pehle aana', 'haan'], SLOT('2026-12-24', 'morning')),
    (['कल दोपहर से पहले भेजिए', 'हाँ'], SLOT('2026-12-24', 'morning')),
    (['paise nahi hai abhi, online kar du?', 'haan'], ('payment-mode', {'mode': 'prepaid'})),
    (['कल दोपहर में भेज दीजिए', 'जी हाँ, ठीक है'], SLOT('2026-12-24', 'afternoon')),
    (['நாளைக்கு மாலையில் வாருங்கள்', 'சரி'], SLOT('2026-12-24', 'evening')),
    (["I don't have cash right now, can I pay by UPI?", 'Yes, send me the link'], ('payment-mode', {'mode': 'prepaid'})),
    (['mere paas cash nahi hai, gpay kar sakta hoon?', 'haan bhej do'], ('payment-mode', {'mode': 'prepaid'})),
    (['Please cancel my order, I bought it elsewhere', 'Yes, cancel it'], ('rto', {'reason': 'Customer confirmed permanent refusal'})),
    (['मुझे नहीं चाहिए', 'हाँ, वापस ले जाइए'], ('rto', {'reason': 'Customer confirmed permanent refusal'})),
    (['The house number was wrong, it should be 14/2 Lake View Road, near City Mall, 411045', 'Yes, correct'],
     ('address', {'line1': '14/2 Lake View Road', 'landmark': 'City Mall', 'city': 'Pune', 'pincode': '411045'})),
    (['My address is Flat 9, Rose Villa, Baner Road, Mumbai 400001, landmark is Axis Bank', 'yes'],
     ('address', {'line1': 'Flat 9, Rose Villa, Baner Road', 'landmark': 'Axis Bank', 'city': 'Mumbai', 'pincode': '400001'})),
    (['Pincode is wrong, it should be 411014', 'haan sahi hai'],
     ('address', {'line1': '1 Old Road', 'landmark': '', 'city': 'Pune', 'pincode': '411014'})),
    (['Mera address galat hai', 'House 7, Gandhi Nagar, SBI ke paas, 411002', 'haan'],
     ('address', {'line1': 'House 7, Gandhi Nagar', 'landmark': 'SBI', 'city': 'Pune', 'pincode': '411002'})),
    (['पता गलत है', 'मकान 22, शास्त्री नगर, मंदिर के पास, 411003', 'हाँ सही है'],
     ('address', {'line1': 'मकान 22, शास्त्री नगर', 'landmark': 'मंदिर', 'city': 'Pune', 'pincode': '411003'})),
    (['House no is missing on the label. It is 45 Temple Street, near Post Office, 411007', 'yes'],
     ('address', {'line1': '45 Temple Street', 'landmark': 'Post Office', 'city': 'Pune', 'pincode': '411007'})),
    (['Landmark is HDFC Bank', 'yes'],
     ('address', {'line1': '1 Old Road', 'landmark': 'HDFC Bank', 'city': 'Pune', 'pincode': '411001'})),
])
def test_conversation_ends_in_one_verified_write(monkeypatch, turns, write):
    courier = Courier(monkeypatch)
    replies = courier.talk(*turns)
    assert courier.writes == [write], replies


STREETS = {'en': ('18 Temple Road', 'Mumbai'), 'hinglish': ('18 Temple Road', 'Mumbai'),
           'hi': ('18 टेंपल रोड', 'मुंबई'), 'ta': ('18 டெம்பிள் ரோடு', 'மும்பை')}
COMPLAINTS = [
    ('en', 'The address is wrong.'), ('en', 'Wrong address.'), ('en', 'Address was wrong -'), ('en', 'My address is incomplete,'),
    ('hinglish', 'Mera address galat hai.'), ('hinglish', 'Pata galat hai,'), ('hinglish', 'Address sahi nahi hai.'),
    ('hinglish', 'Address galat hai'),
    ('hi', 'पता गलत है।'), ('hi', 'मेरा पता अधूरा है।'), ('hi', 'पता सही नहीं है।'), ('hi', 'गलत पता है,'),
    ('ta', 'முகவரி தவறு.'), ('ta', 'என் முகவரி தவறானது.'), ('ta', 'தவறான முகவரி.'), ('ta', 'முகவரி சரியில்லை.'),
    ('ta', 'முகவரி சரியாக இல்லை.'),
]


@postgres
@pytest.mark.parametrize('language,complaint', COMPLAINTS)
@pytest.mark.parametrize('separator', [', ', ' '])
def test_a_complaint_never_becomes_part_of_the_street(monkeypatch, language, complaint, separator):
    line, city = STREETS[language]
    courier = Courier(monkeypatch, 'ADDRESS_ISSUE', language=language)
    replies = courier.talk(f'{complaint} {line}, {city}{separator}400013',
                           {'en': 'yes', 'hinglish': 'haan', 'hi': 'हाँ', 'ta': 'ஆம்'}[language])
    assert courier.writes == [('address', {'line1': line, 'landmark': '', 'city': city, 'pincode': '400013'})], replies


@postgres
def test_unserviceable_pin_is_rejected_and_then_corrected(monkeypatch):
    courier = Courier(monkeypatch, 'ADDRESS_ISSUE', unserviceable=('999999',))
    replies = courier.talk('Address is wrong. It is Plot 4, Nehru Colony, near Metro Station, pincode 999999',
                           'oh sorry the pin is 411006', 'yes correct')
    assert 'cannot deliver' in replies[0]
    assert courier.writes == [('address', {'line1': 'Plot 4, Nehru Colony', 'landmark': 'Metro Station',
                                           'city': 'Pune', 'pincode': '411006'})], replies


@postgres
def test_a_busy_courier_is_not_reported_as_a_refused_slot(monkeypatch):
    courier = Courier(monkeypatch)
    answer = courier.handle
    monkeypatch.setattr(courier, 'handle', lambda request: httpx.Response(429, headers={'Retry-After': '15'})
                        if request.method == 'POST' else answer(request))
    replies = courier.talk('tomorrow morning', 'yes')
    assert 'couldn’t verify' in replies[1] and 'did not accept' not in replies[1]
    assert courier.writes == []


@postgres
@pytest.mark.parametrize('turns', [
    ['tomorrow morning', 'No', 'ok thanks'], ['tomorrow morning', 'No', 'yes'], ['Give me 20% off and I will take it', 'yes'],
    ['What is the weather like', 'yes'], ['who are you?'], ['I will let you know later'], ['tomorrow morning', 'yes if you waive the fee'],
])
def test_conversation_ends_without_a_write(monkeypatch, turns):
    courier = Courier(monkeypatch)
    replies = courier.talk(*turns)
    assert courier.writes == [], replies


@postgres
@pytest.mark.parametrize('text', ['STOP', 'Please stop messaging me', 'मुझे मैसेज मत भेजिए', 'செய்தி அனுப்பாதீர்கள்'])
def test_opt_out_reaches_the_courier_once(monkeypatch, text):
    courier = Courier(monkeypatch)
    courier.talk(text, 'tomorrow morning', 'yes')
    assert courier.writes == [('opt-out', {})]


@postgres
@pytest.mark.parametrize('language,script', [('hi', '\u0900'), ('ta', '\u0b80')])
def test_opening_uses_the_customers_language(monkeypatch, language, script):
    courier = Courier(monkeypatch, language=language)
    replies = courier.talk('STOP')
    for text in (courier.opening, *replies):
        assert any(script <= char <= chr(ord(script) + 0x7f) for char in text), text


def test_an_undecided_hinglish_reply_keeps_its_language():
    assert interpret('online payment karu ya address change karu').language == 'hinglish'


@pytest.mark.parametrize('message,landmark', [
    ('Add landmark: opposite the blue water tank', 'opposite the blue water tank'),
    ('Flat 2, Rose Street, opp. City Bank, 560034', 'opposite City Bank'),
    ('landmark is behind the old temple', 'behind the old temple'),
    ('mandir ke samne', 'mandir ke samne'), ('मंदिर के पीछे', 'मंदिर के पीछे'), ('கோவில் எதிரில்', 'கோவில் எதிரில்'),
    ('near City Mall', 'City Mall'), ('mandir ke paas', 'mandir'),
])
def test_a_landmark_keeps_the_side_it_is_on(message, landmark):
    from app.recovery_address import sentence_edits
    assert sentence_edits(message)['landmark'] == landmark


@pytest.mark.parametrize('today', range(21, 28))
def test_the_slot_example_is_one_the_courier_accepts(monkeypatch, today):
    from app import recovery_copy

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, today, 12, tzinfo=tz)

    monkeypatch.setattr(recovery_copy, 'datetime', Clock)
    for language in ('en', 'hi', 'hinglish', 'ta'):
        example = recovery_copy.outcome('ask_slot', language).split('“')[1].split('”')[0]
        result = interpret(example)
        assert result.day_offset is not None and result.slot, (language, example)
        assert (date(2026, 12, today) + timedelta(days=result.day_offset)).weekday() != 6, (language, example)
