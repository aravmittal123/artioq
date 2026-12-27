import uuid
from datetime import datetime, timedelta, timezone
from threading import Lock
from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base


def uid(): return str(uuid.uuid4())
_last = datetime.min.replace(tzinfo=timezone.utc)
_clock = Lock()


def now():
    """The current time, never the same twice in one process, so rows saved together keep their order."""
    global _last
    with _clock:
        _last = max(datetime.now(timezone.utc), _last + timedelta(microseconds=1))
        return _last


class Tenant(Base):
    __tablename__ = 'tenants'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(24), default='active')


class User(Base):
    __tablename__ = 'users'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Membership(Base):
    __tablename__ = 'tenant_memberships'
    __table_args__ = (UniqueConstraint('tenant_id', 'user_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'))
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'))
    role: Mapped[str] = mapped_column(String(20))


class Brand(Base):
    __tablename__ = 'brands'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    name: Mapped[str] = mapped_column(String(120))
    policy: Mapped[dict] = mapped_column(JSON, default=dict)


class Shipment(Base):
    __tablename__ = 'shipments'
    __table_args__ = (UniqueConstraint('tenant_id', 'awb'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    brand_id: Mapped[str | None] = mapped_column(ForeignKey('brands.id'))
    awb: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(40), default='unknown')
    payment_mode: Mapped[str | None] = mapped_column(String(20))
    preferred_language: Mapped[str | None] = mapped_column(String(20))


class NDREvent(Base):
    __tablename__ = 'ndr_events'
    __table_args__ = (UniqueConstraint('tenant_id', 'external_event_id'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    shipment_id: Mapped[str] = mapped_column(ForeignKey('shipments.id'))
    external_event_id: Mapped[str] = mapped_column(String(120))
    reason: Mapped[str] = mapped_column(String(80))
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Conversation(Base):
    __tablename__ = 'conversations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    ndr_event_id: Mapped[str] = mapped_column(ForeignKey('ndr_events.id'), unique=True)
    state: Mapped[str] = mapped_column(String(40), default='NEW')
    owner: Mapped[str] = mapped_column(String(20), default='AI')
    language: Mapped[str] = mapped_column(String(20), default='en')
    revision: Mapped[int] = mapped_column(Integer, default=0)
    customer_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    customer_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Message(Base):
    __tablename__ = 'messages'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey('conversations.id'), index=True)
    actor: Mapped[str] = mapped_column(String(24))
    channel: Mapped[str] = mapped_column(String(20))
    protected_text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Proposal(Base):
    __tablename__ = 'proposals'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey('conversations.id'))
    revision: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    confirmation_status: Mapped[str] = mapped_column(String(20), default='pending')
    # Unknown for proposals made before migration 0013.
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=now)


class Outcome(Base):
    __tablename__ = 'outcomes'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey('conversations.id'))
    resolution: Mapped[str] = mapped_column(String(40))
    verification: Mapped[str] = mapped_column(String(24), default='pending')


class TMSOperation(Base):
    __tablename__ = 'tms_operations'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    proposal_id: Mapped[str] = mapped_column(ForeignKey('proposals.id'), unique=True)
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True)
    status: Mapped[str] = mapped_column(String(24), default='pending')


class TimelineEvent(Base):
    __tablename__ = 'timeline_events'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    shipment_id: Mapped[str] = mapped_column(ForeignKey('shipments.id'), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Job(Base):
    __tablename__ = 'jobs'
    __table_args__ = (UniqueConstraint('tenant_id', 'idempotency_key'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default='pending')
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class OptOut(Base):
    __tablename__ = 'opt_outs'
    __table_args__ = (UniqueConstraint('tenant_id', 'customer_ref', 'scope'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    customer_ref: Mapped[str] = mapped_column(String(120))
    scope: Mapped[str] = mapped_column(String(40))
    blocked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class DemoWorkspace(Base):
    """Marks a tenant as a synthetic guest workspace. Only these tenants can use the simulated courier or be purged."""
    __tablename__ = 'demo_workspaces'
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), unique=True)
    display_name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DemoCourierShipment(Base):
    __tablename__ = 'demo_courier'
    tenant_id: Mapped[str] = mapped_column(ForeignKey('demo_workspaces.tenant_id'), primary_key=True)
    awb: Mapped[str] = mapped_column(String(100), primary_key=True)
    state: Mapped[dict] = mapped_column(JSON)
    fault: Mapped[str | None] = mapped_column(String(24))
    writes: Mapped[int] = mapped_column(Integer, default=0)
    operation_keys: Mapped[list] = mapped_column(JSON, default=list)


class ProviderUsage(Base):
    __tablename__ = 'provider_usage'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    provider: Mapped[str] = mapped_column(String(60))
    units: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost: Mapped[int] = mapped_column(Integer, default=0)


class VoiceCall(Base):
    __tablename__ = 'voice_calls'
    __table_args__ = (UniqueConstraint('conversation_id', 'mode', 'attempt_number'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey('conversations.id'), index=True)
    authorized_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    status: Mapped[str] = mapped_column(String(24), default='scheduled')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    presented_proposal_id: Mapped[str | None] = mapped_column(ForeignKey('proposals.id'))
    mode: Mapped[str] = mapped_column(String(12), default='simulator')
    attempt_number: Mapped[int] = mapped_column(Integer, default=1)
    provider: Mapped[str | None] = mapped_column(String(24))
    provider_call_id: Mapped[str | None] = mapped_column(String(120))
    interaction_id: Mapped[str | None] = mapped_column(String(160))
    recipient_label: Mapped[str | None] = mapped_column(String(40))
    recipient_masked: Mapped[str | None] = mapped_column(String(20))
    session_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    callback_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    presented_turns: Mapped[int | None] = mapped_column(Integer)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    blockers: Mapped[list] = mapped_column(JSON, default=list)
    outcome: Mapped[str | None] = mapped_column(String(40))
    failure: Mapped[str | None] = mapped_column(String(60))
    language: Mapped[str | None] = mapped_column(String(20))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    reserved_paise: Mapped[int] = mapped_column(Integer, default=0)
    settled_paise: Mapped[int | None] = mapped_column(Integer)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reconcile_count: Mapped[int] = mapped_column(Integer, default=0)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VoiceCallEvent(Base):
    __tablename__ = 'voice_call_events'
    __table_args__ = (UniqueConstraint('call_id', 'event_key'),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    call_id: Mapped[str] = mapped_column(ForeignKey('voice_calls.id', ondelete='CASCADE'), index=True)
    event_key: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(32))
    response: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class VoiceControl(Base):
    __tablename__ = 'voice_control'
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), primary_key=True)
    paused: Mapped[bool] = mapped_column(Boolean, default=True)
    pause_reason: Mapped[str] = mapped_column(String(60), default='not_enabled')
    balance_paise: Mapped[int | None] = mapped_column(Integer)
    balance_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    renewal_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[str | None] = mapped_column(ForeignKey('users.id'))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TelegramLink(Base):
    """Ties one approved Telegram account to one sandbox parcel. The account number stays in the environment."""
    __tablename__ = 'telegram_links'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    shipment_id: Mapped[str] = mapped_column(ForeignKey('shipments.id'), unique=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey('conversations.id'), unique=True)
    created_by: Mapped[str] = mapped_column(ForeignKey('users.id'))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    recipient_label: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TelegramUpdate(Base):
    __tablename__ = 'telegram_updates'
    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    status: Mapped[str] = mapped_column(String(12), default='processing')
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class MessageDelivery(Base):
    """What the messaging provider answered for one outgoing message."""
    __tablename__ = 'message_deliveries'
    message_id: Mapped[str] = mapped_column(ForeignKey('messages.id'), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(ForeignKey('tenants.id'), index=True)
    status: Mapped[str] = mapped_column(String(12), default='sending')
    provider_message_id: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[str | None] = mapped_column(String(24))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
