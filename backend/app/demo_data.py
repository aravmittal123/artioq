"""Synthetic shipments and conversations for guest workspaces. No name, phone number or pilot record is used."""
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import insert, text

from app.brand_policy import BrandPolicy
from app.evaluator import VERIFIED
from app.models import (Brand, Conversation, DemoCourierShipment, Message, NDREvent, OptOut, Outcome, Proposal,
                        Shipment, TimelineEvent, TMSOperation, VoiceCall, VoiceCallEvent, uid)
from app.recovery import INDIA_TIME, REPLIES, SLOT_NAMES
from app.recovery_copy import REMINDERS, opening, outcome

BRANDS = (
    ('Nilgiri Home', BrandPolicy(allow_voice=True)),
    ('Kora Apparel', BrandPolicy(allow_voice=True, tone='professional')),
    ('Saffron Pantry', BrandPolicy(actions=frozenset(('reattempt', 'address', 'rto')))),
)
ADDRESSES = (
    {'line1': '12 Lake View Road', 'landmark': 'Opposite the park', 'city': 'Bengaluru', 'pincode': '560034'},
    {'line1': '48 Station Street', 'landmark': '', 'city': 'Chennai', 'pincode': '600017'},
    {'line1': '7 Garden Lane', 'landmark': 'Near the library', 'city': 'Pune', 'pincode': '411004'},
    {'line1': '221 Mill Colony', 'landmark': '', 'city': 'Jaipur', 'pincode': '302015'},
)
REASONS = ('CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'FUTURE_DELIVERY_REQUESTED', 'CUSTOMER_REFUSED', 'COD_NOT_READY')
YES = {'en': 'Yes', 'hi': 'हाँ', 'hinglish': 'Haan', 'ta': 'ஆம்'}
ASKS = {
    'reattempt': {'en': 'Please deliver tomorrow evening.', 'hi': 'कल शाम को भेज दीजिए।',
                  'hinglish': 'Kal evening mein deliver kar dena.', 'ta': 'நாளை மாலை அனுப்புங்கள்.'},
    'address': {'en': 'The address is wrong. It is 18 Temple Road, near the clinic, 560034',
                'hi': 'पता गलत है। 18 टेंपल रोड, 560034', 'hinglish': 'Address galat hai. 18 Temple Road, 560034',
                'ta': 'முகவரி தவறு. 18 டெம்பிள் ரோடு, 560034'},
    'payment-mode': {'en': 'I want to pay online.', 'hi': 'मुझे ऑनलाइन भुगतान करना है।',
                     'hinglish': 'Mujhe online payment karna hai.', 'ta': 'ஆன்லைனில் பணம் செலுத்த வேண்டும்.'},
    'rto': {'en': 'I refuse this parcel.', 'hi': 'मुझे यह पार्सल नहीं चाहिए।',
            'hinglish': 'Mujhe yeh parcel nahi chahiye.', 'ta': 'இந்தப் பார்சல் வேண்டாம்.'},
    'human': {'en': 'I want to talk to a person.', 'hi': 'मुझे किसी इंसान से बात करनी है।',
              'hinglish': 'Mujhe kisi insaan se baat karni hai.', 'ta': 'நான் ஒரு மனிதரிடம் பேச வேண்டும்.'},
    'vague': {'en': 'I need it later.', 'hi': 'मुझे बाद में चाहिए।', 'hinglish': 'Mujhe baad mein chahiye.',
              'ta': 'எனக்குப் பிறகு வேண்டும்.'},
}
OPERATOR_REPLY = {'en': 'Hello, this is the delivery team. I am checking this for you now.',
                  'hi': 'नमस्ते, मैं डिलीवरी टीम से हूँ। मैं अभी इसकी जाँच कर रहा हूँ।',
                  'hinglish': 'Namaste, main delivery team se hoon. Main abhi check kar raha hoon.',
                  'ta': 'வணக்கம், நான் டெலிவரி குழுவிலிருந்து பேசுகிறேன். இப்போது சரிபார்க்கிறேன்.'}
# Kind and count. Kinds after "new" name how far the conversation went.
MIX = (('new', 7), ('awaiting', 8), ('collecting', 3), ('offered', 4), ('reattempt', 15), ('address', 6),
       ('payment-mode', 5), ('rto', 5), ('opted_out', 2), ('human', 2), ('takeover', 2), ('uncertain', 1))
REASON_FOR = {'address': 'ADDRESS_ISSUE', 'payment-mode': 'COD_NOT_READY', 'rto': 'CUSTOMER_REFUSED'}


def next_slot_day(now, days=1):
    day = now.astimezone(INDIA_TIME).date() + timedelta(days=days)
    return day + timedelta(days=1) if day.weekday() == 6 else day


def courier_state(awb, payment_mode, address):
    return {'awb': awb, 'status': 'NDR', 'next_attempt': None, 'opted_out': False, 'address': address,
            'payment_mode': payment_mode, 'payment_link': None}


class Rows:
    """Collects rows and inserts them with one statement for each table."""
    ORDER = (Brand, Shipment, NDREvent, Conversation, Proposal, Message, TMSOperation, TimelineEvent, OptOut, Outcome,
             DemoCourierShipment, VoiceCall, VoiceCallEvent)

    def __init__(self, tenant_id):
        self.tenant_id, self.rows, self.reattempts = tenant_id, {}, []

    def add(self, model, **values):
        if 'id' in model.__table__.columns:
            values.setdefault('id', uid())
        if 'tenant_id' in model.__table__.columns:
            values['tenant_id'] = self.tenant_id
        self.rows.setdefault(model, []).append(values)
        return values.get('id')

    def save(self, db):
        for model in self.ORDER:
            if self.rows.get(model):
                db.execute(insert(model), self.rows[model])
            if model is Shipment and self.reattempts:
                db.execute(text("""INSERT INTO tms_reattempts(operation_id, tenant_id, awb, attempt_date, slot, status, updated_at)
                    VALUES (:id, :tenant, :awb, :date, :slot, :status, :at)"""), self.reattempts)


def seed(db, tenant_id, user_id):
    now = datetime.now(timezone.utc)
    pick = random.Random(tenant_id)
    rows = Rows(tenant_id)
    brands = [rows.add(Brand, name=name, policy=policy.model_dump(mode='json')) for name, policy in BRANDS]
    kinds = [kind for kind, count in MIX for _ in range(count)]
    pick.shuffle(kinds)
    for index, kind in enumerate(kinds):
        language = pick.choices(('en', 'hi', 'hinglish', 'ta'), (32, 24, 26, 18))[0]
        # Unfinished work is recent. Finished work is spread over two weeks.
        hours = pick.uniform(1, 9) if kind in {'new', 'uncertain'} else pick.uniform(6, 60) if kind in {
            'awaiting', 'collecting', 'offered', 'human', 'takeover'} else pick.uniform(20, 13 * 24)
        occurred = now - timedelta(hours=hours)
        brand = pick.choice((0, 1)) if kind == 'payment-mode' else pick.randrange(3)
        payment = 'COD' if kind == 'payment-mode' or pick.random() < .85 else 'PREPAID'
        _episode(rows, pick, index, kind, language, occurred, brands[brand], payment, user_id, now)
    rows.save(db)


def _episode(rows, pick, index, kind, language, occurred, brand_id, payment, user_id, now):
    awb = f'DEMO{71000000 + index * 7919 % 900000 + pick.randrange(7):08d}'
    address = pick.choice(ADDRESSES)
    state = courier_state(awb, payment, address)
    shipment_id = rows.add(Shipment, brand_id=brand_id, awb=awb, status='NDR', payment_mode=payment,
                           preferred_language=language)
    shipment = rows.rows[Shipment][-1]
    reason = REASON_FOR.get(kind) or pick.choices(REASONS, (42, 16, 18, 8, 16))[0]
    if index % 9 == 0 and kind != 'new':
        # An earlier failed attempt on the same parcel, so events and shipments differ.
        rows.add(NDREvent, shipment_id=shipment_id, external_event_id=f'{awb}-1', reason='CUSTOMER_NOT_REACHABLE',
                 attempt=1, occurred_at=occurred - timedelta(days=1))
    event_id = rows.add(NDREvent, shipment_id=shipment_id, external_event_id=f'{awb}-2', reason=reason,
                        attempt=2 if index % 9 == 0 and kind != 'new' else 1, occurred_at=occurred)
    writes, keys = 0, []
    if kind != 'new':
        writes, keys = _conversation(rows, pick, kind, language, occurred, awb, shipment_id, event_id, reason,
                                     address, state, shipment, user_id, now)
    rows.add(DemoCourierShipment, awb=awb, state=state, writes=writes, operation_keys=keys,
             fault='reads_down' if kind == 'uncertain' else None)


def _conversation(rows, pick, kind, language, occurred, awb, shipment_id, event_id, reason, address, state, shipment,
                  user_id, now):
    conversation_id = uid()
    at = occurred + timedelta(minutes=pick.uniform(4, 24))

    def say(actor, words, channel='chat'):
        rows.add(Message, conversation_id=conversation_id, actor=actor, channel=channel, protected_text=words, created_at=at)

    def mark(event_type, **data):
        rows.add(TimelineEvent, shipment_id=shipment_id, event_type=event_type, created_at=at,
                 metadata_json={'conversation_id': conversation_id, **data})

    def wait(low, high, unit='minutes'):
        nonlocal at
        at = min(at + timedelta(**{unit: pick.uniform(low, high)}), now - timedelta(seconds=30))

    say('agent', opening(reason, language), 'simulator')
    conversation = dict(id=conversation_id, ndr_event_id=event_id, state='CONTACTED', owner='AI', language=language, revision=0)
    if kind == 'awaiting':
        wait(20, 26)
        say('agent', REMINDERS[language], 'simulator')
        mark('simulated_reminder', status='recorded')
        rows.add(Conversation, **conversation)
        return 0, []
    wait(3, 170)
    if kind == 'opted_out':
        say('customer', 'STOP')
        mark('customer_turn', status='STOP_CONTACT')
        mark('opt_out')
        say('agent', outcome('stop', language))
        rows.add(TimelineEvent, shipment_id=shipment_id, event_type='courier_opt_out', created_at=at, metadata_json={'status': 'reserved'})
        wait(1, 3, 'seconds')
        rows.add(TimelineEvent, shipment_id=shipment_id, event_type='courier_opt_out', created_at=at, metadata_json={'status': 'verified'})
        rows.add(OptOut, customer_ref=shipment_id, scope='shipment', blocked_at=at)
        rows.add(Conversation, **{**conversation, 'state': 'OPTED_OUT'})
        state['opted_out'] = True
        return 1, [f'optout:{shipment_id}']
    if kind in {'human', 'takeover'}:
        say('customer', ASKS['human'][language])
        mark('customer_turn', status='CONTINUE')
        mark('human_requested')
        say('agent', outcome('human_request', language))
        rows.add(Outcome, conversation_id=conversation_id, resolution='human_request', verification='local_policy')
        if kind == 'takeover':
            wait(4, 30)
            rows.add(TimelineEvent, shipment_id=shipment_id, event_type='ownership_changed', created_at=at, metadata_json={
                'conversation_id': conversation_id, 'owner': 'HUMAN', 'actor_id': user_id,
                'previous_state': 'CONTACTED', 'reason': 'customer_request'})
            wait(1, 4)
            say('operator', OPERATOR_REPLY[language])
            rows.add(TimelineEvent, shipment_id=shipment_id, event_type='operator_message', created_at=at,
                     metadata_json={'conversation_id': conversation_id, 'actor_id': user_id})
            conversation.update(state='HUMAN_OWNED', owner='HUMAN', revision=1)
        rows.add(Conversation, **conversation)
        return 0, []
    if kind == 'collecting':
        say('customer', ASKS['vague'][language])
        mark('customer_turn', status='CONTINUE')
        say('agent', outcome('ask_slot', language))
        rows.add(Conversation, **{**conversation, 'state': 'COLLECTING'})
        return 0, []

    # A request, an exact offer, a yes, and a checked courier change.
    action = 'reattempt' if kind in {'offered', 'uncertain', 'reattempt'} else kind
    slot = pick.choice(('morning', 'afternoon', 'evening'))
    day = next_slot_day(at)
    if action == 'reattempt':
        payload = {'date': day.isoformat(), 'slot': slot}
        offer = REPLIES[language][0].format(date=payload['date'], slot=SLOT_NAMES.get(language, {}).get(slot, slot))
        asked = {'en': f'Please deliver tomorrow {slot}.', 'hi': f'कल {SLOT_NAMES["hi"][slot]} भेज दीजिए।',
                 'hinglish': f'Kal {SLOT_NAMES["hinglish"][slot]} bhej dena.', 'ta': f'நாளை {SLOT_NAMES["ta"][slot]} அனுப்புங்கள்.'}[language]
        done = VERIFIED[language]
    else:
        asked = ASKS[action][language]
        if action == 'address':
            desired = {**address, 'line1': '18 Temple Road', 'landmark': 'Near the clinic'}
            payload = {'before': address, 'desired': desired}
            offer = (outcome('address_prompt', language) + ', '.join(value for value in desired.values() if value)
                     + outcome('address_confirm_instruction', language))
            done = outcome('address_verified', language)
        elif action == 'payment-mode':
            payload, offer = {'mode': 'prepaid'}, outcome('confirm_prepaid', language)
            done = outcome('prepaid_verified', language)
        else:
            payload = {'reason': 'Customer confirmed permanent refusal'}
            offer, done = outcome('confirm_return', language), outcome('return_verified', language)
    say('customer', asked)
    mark('customer_turn', status='CONTINUE')
    wait(1, 2, 'seconds')
    proposal_id = uid()
    say('agent', offer)
    rows.add(Proposal, id=proposal_id, conversation_id=conversation_id, revision=1, action=action, payload=payload,
             confirmation_status='pending' if kind == 'offered' else 'confirmed', created_at=at)
    conversation.update(state='AWAITING_CONFIRMATION', revision=1)
    if kind == 'offered':
        rows.add(Conversation, **conversation)
        return 0, []
    wait(1, 9)
    say('customer', YES[language])
    mark('customer_turn', status='CONFIRMED')
    wait(1, 2, 'seconds')
    rows.add(TimelineEvent, shipment_id=shipment_id, event_type='tms_operation', created_at=at,
             metadata_json={'operation_id': proposal_id, 'status': 'reserved'})
    status = 'uncertain' if kind == 'uncertain' else pick.choices(('verified', 'observed_match'), (9, 1))[0]
    if status != 'uncertain':
        wait(2, 5, 'seconds')
        rows.add(TimelineEvent, shipment_id=shipment_id, event_type='tms_operation', created_at=at,
                 metadata_json={'operation_id': proposal_id, 'status': status})
        conversation['state'] = 'RESOLVED'
    say('agent', outcome('uncertain', language) if status == 'uncertain' else done)
    if action == 'reattempt':
        state['next_attempt'] = payload
        rows.reattempts.append({'id': proposal_id, 'tenant': rows.tenant_id, 'awb': awb, 'date': day, 'slot': slot,
                                'status': status, 'at': at})
    else:
        rows.add(TMSOperation, proposal_id=proposal_id, idempotency_key=proposal_id, status=status)
        if action == 'address':
            state['address'] = payload['desired']
        elif action == 'payment-mode':
            state.update(payment_mode='PREPAID_PENDING', payment_link=f'https://pay.example.invalid/demo/{awb}')
        else:
            state['status'] = 'RTO_CONFIRMED'
    rows.add(Conversation, **conversation)
    return 1, [proposal_id]
