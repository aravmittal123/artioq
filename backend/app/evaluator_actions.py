"""Prepare and verify confirmed evaluator shipment actions."""
from app.recovery_copy import outcome
import re
import unicodedata
from typing import Literal
from urllib.parse import urlsplit
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.db import SessionLocal
from app.postal_directory import postal_exists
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
REFUSAL = re.compile(r'(?:i (?:permanently refuse|refuse) (?:this|the) (?:parcel|delivery)|'
                     r'return (?:this|the) parcel to origin|mujhe (?:ye|yeh) parcel nahi chahiye|'
                     r'मुझे (?:यह|ये) (?:पार्सल|ऑर्डर) नहीं चाहिए|'
                     r'(?:इस|यह) (?:पार्सल|ऑर्डर) वापस भेज (?:दो|दीजिए)|'
                     r'இந்த (?:பார்சல்|ஆர்டர்) (?:எனக்கு )?வேண்டாம்|'
                     r'இந்த பார்சலை திருப்பி அனுப்புங்கள்)[.!। ]*', re.I)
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
RETURN_REQUEST = re.compile(
    r'(?:(?:i (?:never ordered this|do not want (?:this|the) (?:order|parcel)))[.!]\s*(?:cancel it|send it back)|'
    r'maine (?:yeh? )?order (?:hi )?nahi kiya[.!]\s*cancel karo|'
    r'अब नहीं चाहिए\s*[,।]\s*वापस ले जाइए|'
    r'मैंने यह ऑर्डर नहीं किया[।.]\s*रद्द कीजिए|'
    r'நான் இதை ஆர்டர் செய்யவில்லை[.!]\s*ரத்து செய்யுங்கள்|'
    r'(?:please\s+)?send (?:the|this) parcel back|'
    r'i (?:don[’\x27]t|do not) want (?:it|this parcel) anymore,\s*(?:please )?(?:return it|send it back)|'
    r'nahi chahiye ab,\s*wapas le jao|'
    r'இனி வேண்டாம்,\s*திருப்பி அனுப்புங்கள்)[.!। ]*', re.I,
)
PIN_CORRECTION = re.compile(
    r'^(?:(?:sorry|correction|माफ़ कीजिए|माफ कीजिए|மன்னிக்கவும்)\s*[,.:।]?\s*)?'
    r'(?:it is\s+)?'
    r'(?:(?:the )?(?:correct )?(?:pincode|pin code|pin|पिनकोड|பின்கோடு)\s*(?:is|:)?\s*)?'
    r'([1-9][0-9]{5})(?:\s+(?:है|hai|தான்))?[.!।]?$', re.I,
)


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
    match = FREE_ADDRESS.fullmatch(message)
    if not match and contextual:
        match = FREE_ADDRESS.fullmatch('address: ' + message)
    if match:
        return {field: value.strip() for field, value in match.groupdict().items()}
    notice = ADDRESS_NOTICE.fullmatch(message)
    body = notice['body'].strip() if notice else message if contextual else ''
    pin = PIN_END.search(body)
    if not pin:
        return {}
    line = body[:pin.start()].strip()
    landmark = LANDMARK.search(line)
    result = {'line1': line[:landmark.start()].strip() if landmark else line, 'pincode': pin['pin']}
    if landmark:
        result['landmark'] = (landmark['first'] or landmark['last']).strip()
    return result if result['line1'] and any(char.isdecimal() for char in result['line1']) else {}


def requested_action(message, interpretation, *, collecting_address=False):
    message = normalize_message(message)
    if REFUSAL.fullmatch(message) or RETURN_REQUEST.fullmatch(message):
        return 'rto'
    if FREE_ADDRESS.fullmatch(message) and not interpretation['secondary'] and not interpretation['negated']:
        return 'address'
    if ADDRESS_NOTICE.fullmatch(message) and not interpretation['secondary'] and not interpretation['negated']:
        return 'address'
    if (collecting_address and interpretation['primary'] in {'unknown', 'address_update'}
            and not interpretation['secondary'] and not interpretation['negated']
            and address_edits(message, contextual=True)):
        return 'address'
    if interpretation['needs_clarification'] or interpretation['negated']:
        return None
    if interpretation['primary'] == 'address_update':
        return 'address'
    if interpretation['primary'] == 'prepaid':
        return 'payment-mode'
    return None


def postal_issue(pincode: str) -> str | None:
    try:
        exists = postal_exists(pincode, settings().postal_directory_csv)
    except (OSError, ValueError):
        return 'postal_unavailable'
    return 'pincode_unknown' if exists is False else None


async def prepare(gateway, awb, action, message, *, collecting_address=False, prior_address=None, language='en'):
    if action == 'rto':
        return {'reason': 'Customer confirmed permanent refusal'}, outcome('confirm_return', language)
    state = await gateway.get_shipment(awb)
    if state.opted_out:
        return None, outcome('already_opted_out', language)
    if action == 'payment-mode':
        if state.payment_mode != 'COD':
            return None, outcome('cod_only', language)
        return {'mode': 'prepaid'}, outcome('confirm_prepaid', language)
    normalized = normalize_message(message)
    correction = PIN_CORRECTION.fullmatch(normalized) if prior_address else None
    edits = (prior_address | {'pincode': correction[1]}) if correction else address_edits(
        normalized, contextual=collecting_address)
    if not edits:
        return None, outcome('address_fields', language)
    current = {field: (state.address or {}).get(field) or '' for field in FIELDS}
    desired = current | edits
    if (any(not desired[field] for field in ('line1', 'city', 'pincode'))
            or any(len(value) > 200 for value in desired.values())
            or not re.fullmatch(r'[1-9][0-9]{5}', desired['pincode'])):
        return None, outcome('address_missing', language)
    if issue := postal_issue(desired['pincode']):
        return None, outcome(issue, language)
    if not await gateway.serviceable(desired['pincode']):
        return None, outcome('pincode_unserviceable', language)
    return {'before': current, 'desired': desired}, (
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
                if issue := postal_issue(body['pincode']):
                    finish(proposal.id, shipment, 'rejected')
                    return outcome(issue, language), False
                try:
                    eligible = await gateway.serviceable(body['pincode'])
                except TMSError:
                    finish(proposal.id, shipment, 'rejected')
                    return outcome('courier_unavailable', language), False
                if not eligible:
                    finish(proposal.id, shipment, 'rejected')
                    return outcome('pincode_unserviceable', language), False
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
