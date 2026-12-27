"""Prepare and verify confirmed evaluator shipment actions."""
from app.recovery_copy import address_question, outcome
import re
import unicodedata
from typing import Literal
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.db import SessionLocal
from app.pin_verification import verify_pin
from app.address_dialogue import AddressTurn, compose, draft_of, empty_draft, has_moved, house_correction, missing_parts, plausible, read_turn, same_place, well_known
from app.recovery_address import corrected_pin, read_sentence, sentence_edits
from app.recovery_intent import is_explicit_refusal
from app.recovery_language import has_time_reference
from app.models import TMSOperation
from app.tms import TMSError, UncertainWrite
from app.write_authorization import append_operation_event, dispatch_guard, lock_confirmed_proposal
from app.reconciliation_jobs import queue_reconciliation

FIELDS = ('line1', 'landmark', 'city', 'pincode')


class AddressFields(BaseModel):
    model_config = ConfigDict(extra='forbid')
    line1: str = Field(min_length=1, max_length=200)
    landmark: str = Field(max_length=200)
    city: str = Field(min_length=1, max_length=200)
    pincode: str = Field(pattern=r'^[1-9][0-9]{5}$')


class AddressChange(BaseModel):
    model_config = ConfigDict(extra='forbid')
    before: dict[str, str]
    desired: AddressFields
    draft: dict | None = None  # How the offer was built. It is never sent to the courier.


class PrepaidRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['prepaid']


class ReturnRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reason: Literal['Customer confirmed permanent refusal']


ACTION_PAYLOADS = {'address': AddressChange, 'payment-mode': PrepaidRequest, 'rto': ReturnRequest}


def validated_payload(action, payload):
    try:
        model = ACTION_PAYLOADS[action].model_validate(payload)
        if isinstance(model, AddressChange) and set(model.before) != set(FIELDS):
            raise ValueError('Invalid original address')
    except (KeyError, ValueError, ValidationError):
        raise TMSError('invalid_action') from None
    return model.model_dump()

FIELD_LABELS = {
    'line1': ('line1', 'street', 'सड़क', 'मकान', 'theru', 'தெரு'),
    'landmark': ('landmark', 'निशानी', 'पहचान', 'அடையாளம்'),
    'city': ('city', 'शहर', 'shehar', 'நகரம்'),
    'pincode': ('pincode', 'pin code', 'पिनकोड', 'पिन कोड', 'அஞ்சல் குறியீடு'),
}
LABEL_TO_FIELD = {label: field for field, labels in FIELD_LABELS.items() for label in labels}
ADDRESS_FIELDS = re.compile(r'(?:^|[;\n])\s*(' + '|'.join(map(re.escape, LABEL_TO_FIELD))
                            + r')\s*:\s*([^;\n]+)', re.I)
FREE_ADDRESS = re.compile(
    r'^\s*(?:(?:change|update|correct)\s+(?:(?:my|the)\s+)?address\s+to|'
    r'(?:mera |naya )?(?:address|pata)(?: change karo| badal do)?|'
    r'(?:मेरा |नया )?पता(?: बदलें| बदल दो)?|'
    r'(?:எனது |புதிய )?முகவரி(?: மாற்றவும்)?)\s*[:：]?\s+'
    r'(?P<line1>[^,;\n]+),\s*(?P<city>[^,;\n\d]+),?\s+(?P<pincode>[1-9][0-9]{5})\s*[.!।]?\s*$',
    re.I,
)
ADDRESS_NOTICE = re.compile(
    r'^\s*(?:the address is wrong|house (?:no\.?|number) is missing|address galat hai|'
    r'ghar ka number missing tha|पता गलत है|முகவரி தவறு)[.!।:]\s*'
    r'(?:(?:it is|full address)\s*:?\s*)?(?P<body>.+)$', re.I | re.S,
)
PIN_END = re.compile(r'[,;]\s*(?:(?:pin(?:\s*code)?|पिन\s*कोड|பின்கோடு)\s*:?\s*)?'
                     r'(?P<pin>[0-9]{5,6})\s*[.!।]?$', re.I)
LANDMARK = re.compile(r'[,;]\s*(?:landmark\s*:?\s*|near\s+)(?P<first>[^,;]+)$|'
                      r'[,;]\s*(?P<last>[^,;]+?)\s+(?:ke paas|के पास|அருகில்)$', re.I)
# "The address is wrong." says why the customer writes. It is never part of the street.
_ADDRESS_NOUN = frozenset('address addres adress pata पता முகவரி விலாசம்'.split())
_FAULT = frozenset("""wrong incorrect incomplete galat adhura गलत ग़लत अधूरा தவறு தவறான தவறானது தவறாக சரியில்லை""".split())
_NEGATION = frozenset('not nahi nahin नहीं இல்லை'.split())
_RIGHT = frozenset('correct right complete sahi poora सही पूरा சரியாக முழுமையாக'.split())
_COMPLAINT_FILLER = frozenset("""the my our your this it is was has have you label on ka ki mera meri mere ghar hai tha
मेरा मेरी घर का यह है था என் எனது உள்ளது இருக்கிறது""".split())


def without_complaint(message):
    """Drop a leading clause that only says the address is wrong."""
    clause = re.match(r'[^\d.!।,;:\-–\n]+', message)
    words = clause[0].casefold().split() if clause else []
    known = set(words)
    faulty = bool(known & _FAULT) != bool(known & _NEGATION and known & _RIGHT)
    if (faulty and known & _ADDRESS_NOUN
            and known <= _ADDRESS_NOUN | _FAULT | _NEGATION | _RIGHT | _COMPLAINT_FILLER):
        return message[clause.end():].lstrip(' .!।,;:-–\n')
    return message


def normalize_message(message):
    value = unicodedata.normalize('NFKC', message).strip()
    return ''.join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in value)


def address_edits(message, *, contextual=False):
    fields = ADDRESS_FIELDS.findall(message)
    if fields:
        edits = {}
        for label, value in fields:
            field = LABEL_TO_FIELD[label.casefold()]
            if field in edits or not value.strip():
                return {}
            edits[field] = value.strip()
        return edits
    stated = without_complaint(message)
    if stated != message and {'line1', 'pincode'} <= (edits := sentence_edits(stated)).keys():
        return edits
    match = FREE_ADDRESS.fullmatch(message)
    if not match and contextual:
        match = FREE_ADDRESS.fullmatch('address: ' + message)
        if match and not any(char.isdecimal() for char in match['line1']):
            match = None  # A message like "oh, it is 560095" gives a PIN code, not a street.
    if match:
        return {field: value.strip() for field, value in match.groupdict().items()}
    notice = ADDRESS_NOTICE.fullmatch(message)
    body = notice['body'].strip() if notice else message if contextual else ''
    pin = PIN_END.search(body)
    if not pin:
        return sentence_edits(message)
    line = body[:pin.start()].strip()
    landmark = LANDMARK.search(line)
    result = {'line1': line[:landmark.start()].strip() if landmark else line, 'pincode': pin['pin']}
    if landmark:
        result['landmark'] = (landmark['first'] or landmark['last']).strip()
    if not notice or not result['line1'] or not any(char.isdecimal() for char in result['line1']):
        # A five-digit PIN is kept as written so the reply can ask for the missing digit.
        return sentence_edits(message) or (result if any(char.isdecimal() for char in result['line1']) else {})
    return result


_LABELLED_PIN = re.compile(r'(?<!\w)(?:pin|zip|postal|पिन|பின்|அஞ்சல்)', re.I)


_WRONG_PIN = re.compile(r'(?P<label>(?:(?:my|the|mera|new|correct|sahi) )*(?:pin|pincode|zip|पिन|पिनकोड|பின்|பின்கோடு|அஞ்சல்)(?: ?(?:code|number|no|कोड|नंबर|கோடு|குறியீடு))?'
                        r'(?: is| hai| है|:)? *)?(?P<digits>\d+)(?: hai| है)?', re.I)


_REMARK = re.compile(r'\b(?:please|pls|hurry|nice|good|great|here|cool|fine|wow|hey|hi|who|why|jaldi|accha|acha|achha|bhai)\b|जल्दी|अच्छा|भाई|சீக்கிரம்|நன்று', re.I)


def address_turn(message, *, proposal=None):
    turn = _address_turn(message, proposal=proposal)
    return turn if ADDRESS_FIELDS.search(normalize_message(message)) else plausible(turn)


def _address_turn(message, *, proposal=None):
    """Read one address message against the draft or offer it answers."""
    message = normalize_message(message)
    draft = draft_of(proposal) if proposal else empty_draft()
    known = (proposal.payload or {}).get('desired') or {} if proposal else {}
    missing = () if draft['offered'] else missing_parts(draft) if draft['moved'] else [
        name for name in draft['cleared'] if name not in draft['given']]
    if ADDRESS_FIELDS.search(message):
        return AddressTurn(given=address_edits(message), moved=has_moved(message))
    if (wrong_pin := _WRONG_PIN.fullmatch(message.strip(' .!?'))) and len(wrong_pin['digits']) != 6 and (wrong_pin['label'] or len(wrong_pin['digits']) > 3):
        return AddressTurn(rejected={'pincode': draft['given'].get('pincode') or known.get('pincode') or wrong_pin['digits']})  # A PIN code has six digits, so Artioq asks for it again.
    if house := house_correction(message):
        # Only the number changes. The street, city and PIN code around it stay as they are.
        return AddressTurn(given={'house': list(house)})
    turn = read_turn(message, known=known, missing=missing, city_known=draft['moved'] and bool(draft['given'].get('city')))
    if turn.moved or draft['moved']:
        if pin := corrected_pin(message):
            return AddressTurn(given={'pincode': pin}, moved=turn.moved)
        if FREE_ADDRESS.fullmatch(message) and not turn.rejected:
            return AddressTurn(given=address_edits(message), moved=turn.moved)
        return turn
    if draft['offered'] and draft['given'].get('line1') and not turn and not {'city', 'region'} & draft['given'].keys() and not has_time_reference(message):
        # A customer who gave only a new street and then one name is naming the city, which the offer still shows as the old one.
        named = read_turn(message, known=known, missing=('city',))
        if named.given.keys() == {'city'} and len(message.split()) <= 2 and not _REMARK.search(message) and not same_place(named.given['city'], known.get('city')):
            return named
    # The earlier rules read ordinary corrections well. They may not be used when they would lose part of the message.
    edits = address_edits(message, contextual=bool(proposal and proposal.confirmation_status == 'collecting'))
    _, unread = read_sentence(message)
    if ({'line1', 'pincode'} <= edits.keys() and not unread and 'region' not in turn.given
            and not turn.rejected.keys() & {'city', 'pincode'} and ('city' not in missing or 'city' in edits)):
        return AddressTurn(given=edits)
    if turn.rejected or turn.refused or 'region' in turn.given:
        if not turn.rejected and (pin := corrected_pin(message)):
            return AddressTurn(given={'pincode': pin})
        return turn
    if proposal and (pin := corrected_pin(message)):
        return AddressTurn(given={'pincode': pin})
    if not edits or (unread or 'city' in missing) and turn.given.keys() - edits.keys():
        return turn
    return AddressTurn(given=edits)


def requested_action(message, interpretation, *, collecting_address=False, turn=None, active=False, address_issue=False):
    """`turn` is the message read as an address, and `active` says that an address is already being discussed."""
    # After a move the address comes first. A delivery day for the old address is of no use.
    extra = set(interpretation['secondary']) - ({'reattempt'} if turn and turn.moved else set())
    if turn and not is_explicit_refusal(message) and not extra:
        others = {interpretation['primary'], *interpretation['negated']} - {'unknown', 'address_update'}
        corrects = turn.rejected and turn.given and (
            address_issue or 'address_update' in interpretation['negated'] or 'pincode' in turn.given | turn.rejected
            or well_known(turn.rejected.get('city')))
        names_part = '' in turn.rejected.values()  # "The city is wrong"
        # When the courier could not find the address, a part of an address is an answer and not idle talk.
        about_address = (active or turn.moved or corrects or names_part or address_issue or 'house' in turn.given
                         or 'pincode' in turn.given and _LABELLED_PIN.search(message))
        if not others and about_address:
            return 'address'
    if active and not turn and not is_explicit_refusal(message) and interpretation['primary'] in {'unknown', 'address_update'}:
        return None  # Nothing new was said about the address, so the same offer must not be made again.
    message = normalize_message(message)
    if is_explicit_refusal(message):
        return 'rto'
    if FREE_ADDRESS.fullmatch(message) and not interpretation['secondary'] and not interpretation['negated']:
        return 'address'
    if (not interpretation['secondary'] and (stated := without_complaint(message)) != message
            and {'line1', 'pincode'} <= sentence_edits(stated).keys()):
        return 'address'
    if ADDRESS_NOTICE.fullmatch(message) and not interpretation['secondary'] and not interpretation['negated']:
        return 'address'
    if (collecting_address and interpretation['primary'] in {'unknown', 'address_update'}
            and not interpretation['secondary'] and not interpretation['negated']
            and address_edits(message, contextual=True)):
        return 'address'
    if (interpretation['primary'] == 'unknown' and not interpretation['negated']
            and {'line1', 'pincode'} <= sentence_edits(message).keys()):
        return 'address'  # A street and PIN together are an address even without the word.
    if interpretation['needs_clarification'] or interpretation['negated']:
        return None
    if interpretation['primary'] == 'address_update':
        return 'address'
    if interpretation['primary'] == 'prepaid':
        return 'payment-mode'
    return None


async def address_pin_issue(pincode, gateway):
    config = settings()
    directory = config.postal_directory_csv
    result = await verify_pin(pincode, gateway, directory=directory,
                              max_age_days=config.postal_directory_max_age_days)
    return result.address_issue(postal_required=bool(directory))


async def prepare(gateway, awb, action, *, draft=None, language='en'):
    if action == 'rto':
        return {'reason': 'Customer confirmed permanent refusal'}, outcome('confirm_return', language)
    state = await gateway.get_shipment(awb)
    if state.opted_out:
        return None, outcome('already_opted_out', language)
    if action == 'payment-mode':
        if state.payment_mode != 'COD':
            return None, outcome('cod_only', language)
        return {'mode': 'prepaid'}, outcome('confirm_prepaid', language)
    current = {field: (state.address or {}).get(field) or '' for field in FIELDS}
    if not draft['given'] and not draft['cleared'] and not draft['moved']:
        return None, outcome('address_fields', language)
    desired = compose(draft, current)
    if desired == current and not draft['moved']:
        return None, outcome('address_same', language)  # Offering the address already on file would change nothing.
    if missing := missing_parts(draft, current):
        # There is no point in asking for the city of a PIN code that the courier cannot reach.
        if missing == ['city'] and (issue := await address_pin_issue(desired['pincode'], gateway)):
            return None, outcome(issue, language)
        return None, address_question(missing, language, moved=draft['moved'])
    if any(len(value) > 200 for value in desired.values()):
        return None, outcome('address_missing', language)
    if issue := await address_pin_issue(desired['pincode'], gateway):
        return None, outcome(issue, language)
    return {'before': current, 'desired': desired, 'draft': draft | {'offered': True}}, (
        outcome('address_prompt', language) + ', '.join(desired[field] for field in FIELDS if desired[field])
        + outcome('address_confirm_instruction', language)
    )


def reserve(expected, shipment):
    proposal_id, tenant_id = expected.id, shipment.tenant_id
    with SessionLocal.begin() as db:
        try:
            proposal, locked_shipment = lock_confirmed_proposal(
                db, tenant_id, proposal_id, expected.action, shipment.awb)
        except TMSError:
            return False, 'rejected'
        if proposal.payload != expected.payload:
            return False, 'rejected'
        created = db.scalar(insert(TMSOperation).values(
            tenant_id=tenant_id, proposal_id=proposal_id, idempotency_key=proposal_id,
            status='uncertain',
        ).on_conflict_do_nothing().returning(TMSOperation.id))
        status = db.scalar(select(TMSOperation.status).where(
            TMSOperation.proposal_id == proposal_id, TMSOperation.tenant_id == tenant_id))
        if created:
            append_operation_event(db, tenant_id, locked_shipment.id, proposal_id, 'reserved')
            queue_reconciliation(db, tenant_id, proposal_id, 'action')
        return bool(created), status


def finish(proposal_id, shipment, status):
    tenant_id = shipment.tenant_id
    with SessionLocal.begin() as db:
        changed = db.scalar(update(TMSOperation).where(
            TMSOperation.proposal_id == proposal_id, TMSOperation.tenant_id == tenant_id,
            TMSOperation.status == 'uncertain',
        ).values(status=status).returning(TMSOperation.id))
        if changed:
            append_operation_event(db, tenant_id, shipment.id, proposal_id, status)


def match(state, action, payload):
    if action == 'address':
        return all(((state.address or {}).get(k) or '') == v for k, v in payload['desired'].items())
    if action == 'payment-mode':
        return state.payment_mode in {'PREPAID_PENDING', 'PREPAID'}
    return state.status == 'RTO_CONFIRMED'


async def execute(gateway, shipment, proposal, *, language='en'):
    action = proposal.action
    try:
        payload = validated_payload(action, proposal.payload)
    except TMSError:
        return outcome('invalid_proposal', language), False
    created, status = reserve(proposal, shipment)
    if status == 'rejected':
        return outcome('write_rejected', language), False
    receipt = None
    try:
        if created:
            state = await gateway.get_shipment(shipment.awb)
            stale_address = action == 'address' and any(
                ((state.address or {}).get(k) or '') != v for k, v in payload['before'].items())
            if state.opted_out or stale_address or (action == 'payment-mode' and state.payment_mode != 'COD'):
                finish(proposal.id, shipment, 'rejected')
                return outcome('shipment_changed', language), False
            body = payload['desired'] if action == 'address' else payload
            if action == 'address':
                if issue := await address_pin_issue(body['pincode'], gateway):
                    finish(proposal.id, shipment, 'rejected')
                    return outcome(issue, language), False
            try:
                receipt = await gateway.update_shipment(
                    shipment.awb, action, body, proposal.id,
                    before_dispatch=dispatch_guard(shipment.tenant_id, proposal.id, action,
                                                   shipment.awb, proposal.payload),
                )
            except UncertainWrite:
                pass
        state = await gateway.get_shipment(shipment.awb)
        if match(state, action, payload):
            finish(proposal.id, shipment, 'verified')
            if action == 'payment-mode':
                link = state.payment_link or (receipt.payment_link if receipt and receipt.awb == shipment.awb else None)
                parts = urlsplit(link) if link else None
                safe = parts and parts.scheme == 'https' and parts.hostname and not parts.username and not parts.password
                return (outcome('prepaid_verified', language)
                        + (outcome('payment_link', language) + link if safe else ''), True)
            if action == 'address':
                return outcome('address_verified', language), True
            return outcome('return_verified', language), True
    except TMSError as error:
        if created and error.category in {'validation', 'authentication', 'authorization', 'not_found',
                                           'action_not_confirmed', 'operation_conflict', 'operation_not_found'}:
            finish(proposal.id, shipment, 'rejected')
    return outcome('uncertain', language), False
