"""Prepare and verify confirmed evaluator shipment actions."""
import re
from urllib.parse import urlsplit

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from app.db import SessionLocal
from app.models import Conversation, NDREvent, Proposal, TMSOperation
from app.recovery import blocked
from app.tms import TMSError, UncertainWrite

FIELDS = ('line1', 'landmark', 'city', 'pincode')
ADDRESS_FIELDS = re.compile(r'(?:^|[;\n])\s*(line1|landmark|city|pincode)\s*:\s*([^;\n]+)', re.I)
REFUSAL = re.compile(r'(?:i (?:permanently refuse|refuse) (?:this|the) (?:parcel|delivery)|'
                     r'return (?:this|the) parcel to origin|mujhe (?:ye|yeh) parcel nahi chahiye|'
                     r'मुझे यह पार्सल नहीं चाहिए|இந்த பார்சல் வேண்டாம்)[.!। ]*', re.I)
FREE_ADDRESS = re.compile(
    r'^\s*(?:change|update|correct)\s+(?:my\s+|the\s+)?address\s+to\s+'
    r'(?P<line1>[^,;\n]+),\s*(?P<city>[^,;\n\d]+),?\s+(?P<pincode>[1-9][0-9]{5})\s*[.!]?\s*$',
    re.I,
)


def requested_action(message, interpretation):
    if REFUSAL.fullmatch(message.strip()):
        return 'rto'
    if interpretation['needs_clarification'] or interpretation['negated']:
        return None
    if interpretation['primary'] == 'address_update':
        return 'address'
    if interpretation['primary'] == 'prepaid':
        return 'payment-mode'
    return None


async def prepare(gateway, awb, action, message):
    if action == 'rto':
        return {'reason': 'Customer confirmed permanent refusal'}, (
            'Please confirm that you permanently refuse this parcel and want it returned to the sender.')
    state = await gateway.get_shipment(awb)
    if state.opted_out:
        return None, 'This shipment has opted out of contact.'
    if action == 'payment-mode':
        if state.payment_mode != 'COD':
            return None, 'Only a cash-on-delivery shipment can request a new prepaid link here.'
        return {'mode': 'prepaid'}, 'Would you like me to request a prepaid payment link? Reply yes to confirm.'
    edits = {key.lower(): value.strip() for key, value in ADDRESS_FIELDS.findall(message)}
    if not edits and (matched := FREE_ADDRESS.fullmatch(message)):
        edits = {key: value.strip() for key, value in matched.groupdict().items()}
    if not edits:
        return None, 'Which fields should I change? Use line1: …; landmark: …; city: …; pincode: …'
    current = {field: (state.address or {}).get(field) or '' for field in FIELDS}
    desired = current | edits
    if (any(not desired[field] for field in ('line1', 'city', 'pincode'))
            or any(len(value) > 200 for value in desired.values())
            or not re.fullmatch(r'[1-9][0-9]{5}', desired['pincode'])):
        return None, 'Please supply a street address, city, and six-digit delivery pincode.'
    if not await gateway.serviceable(desired['pincode']):
        return None, 'That pincode is not serviceable. Please check the delivery pincode.'
    return {'before': current, 'desired': desired}, 'Please confirm this delivery address: ' + ', '.join(
        desired[field] for field in FIELDS if desired[field]) + '. Reply yes to confirm.'


def reserve(proposal_id, tenant_id):
    with SessionLocal.begin() as db:
        row = db.execute(select(Proposal, Conversation, NDREvent)
            .join(Conversation, Conversation.id == Proposal.conversation_id)
            .join(NDREvent, NDREvent.id == Conversation.ndr_event_id)
            .where(Proposal.id == proposal_id, Proposal.tenant_id == tenant_id,
                   Conversation.tenant_id == tenant_id, NDREvent.tenant_id == tenant_id)
            .with_for_update(of=Conversation)).one_or_none()
        if row is None:
            return False, 'rejected'
        proposal, conversation, event = row
        if (proposal.confirmation_status != 'confirmed' or proposal.revision != conversation.revision
                or blocked(db, tenant_id, event.shipment_id)):
            return False, 'rejected'
        created = db.scalar(insert(TMSOperation).values(
            tenant_id=tenant_id, proposal_id=proposal_id, idempotency_key=proposal_id,
            status='uncertain',
        ).on_conflict_do_nothing().returning(TMSOperation.id))
        status = db.scalar(select(TMSOperation.status).where(
            TMSOperation.proposal_id == proposal_id, TMSOperation.tenant_id == tenant_id))
        return bool(created), status


def finish(proposal_id, tenant_id, status):
    with SessionLocal.begin() as db:
        db.execute(update(TMSOperation).where(
            TMSOperation.proposal_id == proposal_id, TMSOperation.tenant_id == tenant_id,
            TMSOperation.status == 'uncertain',
        ).values(status=status))


def match(state, action, payload):
    if action == 'address':
        return all(((state.address or {}).get(k) or '') == v for k, v in payload['desired'].items())
    if action == 'payment-mode':
        return state.payment_mode in {'PREPAID_PENDING', 'PREPAID'}
    return state.status == 'RTO_CONFIRMED'


async def execute(gateway, shipment, proposal):
    action, payload = proposal.action, proposal.payload
    created, status = reserve(proposal.id, shipment.tenant_id)
    if status == 'rejected':
        return 'The courier update could not be applied. The delivery team can help.', False
    receipt = None
    try:
        if created:
            state = await gateway.get_shipment(shipment.awb)
            stale_address = action == 'address' and any(
                ((state.address or {}).get(k) or '') != v for k, v in payload['before'].items())
            if state.opted_out or stale_address or (action == 'payment-mode' and state.payment_mode != 'COD'):
                finish(proposal.id, shipment.tenant_id, 'rejected')
                return 'The shipment changed before I could apply this request. Please contact the delivery team.', False
            body = payload['desired'] if action == 'address' else payload
            try:
                receipt = await gateway.update_shipment(shipment.awb, action, body, proposal.id)
            except UncertainWrite:
                pass
        state = await gateway.get_shipment(shipment.awb)
        if match(state, action, payload):
            finish(proposal.id, shipment.tenant_id, 'verified')
            if action == 'payment-mode':
                link = state.payment_link or (receipt.payment_link if receipt and receipt.awb == shipment.awb else None)
                parts = urlsplit(link) if link else None
                safe = parts and parts.scheme == 'https' and parts.hostname and not parts.username and not parts.password
                return ('The courier recorded the prepaid request. Payment is not confirmed.'
                        + (f' Payment link: {link}' if safe else ''), True)
            if action == 'address':
                return 'The courier confirmed the updated delivery address.', True
            return 'The courier confirmed return to sender.', True
    except TMSError as error:
        if created and error.category in {'validation', 'authentication', 'authorization', 'not_found'}:
            finish(proposal.id, shipment.tenant_id, 'rejected')
    return 'I couldn’t verify the courier update yet. The delivery team can check it.', False
