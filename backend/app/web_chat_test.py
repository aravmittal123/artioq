"""Disposable sandbox parcels for an administrator to test a genuine channel, and the web chat test itself.

The administrator plays the customer through the normal customer link, so the engine, the token check and the courier
writes are the ones a customer would use. No operational number counts these parcels.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import evaluator
from app.brand_policy import shipment_policy
from app.config import settings
from app.db import get_db
from app.demo_courier import WEB_TEST_EVENT
from app.evaluator import record_reply
from app.models import Conversation, NDREvent, TimelineEvent, User
from app.reconciliation_jobs import courier_linked
from app.recovery_copy import opening
from app.security import current_user, require_membership
from app.state import transition
from app.tms import Page, TMSError
from app.tms_sync import checkpoint, persist_page
from app.web_security import Throttle

router = APIRouter(prefix='/api/v1')
LINK_HOURS = 24
new_tests = Throttle(limit=10, seconds=600)


class NewTest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    language: Literal['en', 'hi', 'hinglish', 'ta'] = 'en'
    reason: Literal['CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'FUTURE_DELIVERY_REQUESTED', 'CUSTOMER_REFUSED',
                    'COD_NOT_READY'] = 'CUSTOMER_NOT_REACHABLE'


def sandbox_admin(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    require_membership(tenant_id, user, db, ('admin',))
    if not courier_linked(tenant_id):
        raise HTTPException(409, 'This workspace is not linked to the Dellivery sandbox')
    db.commit()
    return user


def sandbox_parcel(db, tenant_id, data):
    """Make a disposable sandbox parcel. Returns its AWB, failed delivery and locked conversation."""
    if new_tests.blocked(tenant_id):
        raise HTTPException(429, 'Too many new tests. Try again in a few minutes.')
    new_tests.hit(tenant_id)
    db.rollback()  # No connection is held while the courier answers.

    async def make():
        async with evaluator.gateway_for(settings().tms_api_key.get_secret_value()) as gateway:
            awb = await gateway.create_sandbox_event(data.reason, data.language)
            return await gateway.find_open_events(awb)

    try:
        events = asyncio.run(make())
    except TMSError:
        events = []
    if len(events) != 1:
        raise HTTPException(503, 'The Dellivery sandbox did not create a test parcel. Try again.')
    checkpoint(tenant_id)
    persist_page(tenant_id, Page(data=events, page=1, per_page=50, total=1, next_page=None), None)
    event = db.scalar(select(NDREvent).where(
        NDREvent.tenant_id == tenant_id, NDREvent.external_event_id == events[0].ndr_id).with_for_update())
    conversation = db.scalar(select(Conversation).where(
        Conversation.tenant_id == tenant_id, Conversation.ndr_event_id == event.id).with_for_update())
    if conversation is None:  # Its existence also keeps the outreach simulator away from this parcel.
        policy = shipment_policy(db, tenant_id, event.shipment_id)
        conversation = Conversation(tenant_id=tenant_id, ndr_event_id=event.id, state='NEW',
                                    language=policy.language(events[0].preferred_language or data.language))
        db.add(conversation)
        db.flush()
    return events[0].awb, event, conversation


@router.post('/tenants/{tenant_id}/web-tests', status_code=201)
def create_web_test(tenant_id: str, data: NewTest, user: User = Depends(sandbox_admin), db: Session = Depends(get_db)):
    """Open a web chat about a new sandbox parcel. A confirmed change is written to the sandbox and read back."""
    user_id = user.id
    awb, event, conversation = sandbox_parcel(db, tenant_id, data)
    token = token_urlsafe(32)
    conversation.customer_token_hash = sha256(token.encode()).hexdigest()
    conversation.customer_token_expires_at = expires = datetime.now(timezone.utc) + timedelta(hours=LINK_HOURS)
    if conversation.state == 'NEW':
        conversation.state = transition(conversation.state, 'CONTACTED')
    db.add(TimelineEvent(tenant_id=tenant_id, shipment_id=event.shipment_id, event_type=WEB_TEST_EVENT,
                         metadata_json={'conversation_id': conversation.id, 'actor_id': user_id}))
    policy = shipment_policy(db, tenant_id, event.shipment_id)
    record_reply(db, conversation, opening(event.reason, conversation.language, policy.tone), 'chat')
    db.commit()
    return {'chat_path': f'/recovery?conversation={conversation.id}#token={token}', 'expires_at': expires, 'awb': awb,
            'event_id': event.id}
