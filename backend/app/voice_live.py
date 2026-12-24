"""Genuine outbound calls: eligibility, prepaid credit reservation, durable dispatch and reconciliation."""
import re
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import settings
from app.console_health import observe
from app.db import get_db
from app.models import Job, NDREvent, Conversation, TimelineEvent, User, VoiceCall, VoiceCallEvent, VoiceControl, uid
from app.recovery import INDIA_TIME
from app.sarvam import (CALL_REFERENCE, INDIAN_MOBILE, LANGUAGE_NAMES, OutboundCall, SarvamError, SarvamVoice,
                        UncertainCall, status_for)
from app.security import current_user, require_membership
from app.voice_simulator import TERMINAL, append, episode_blockers, lock_episode, permitted_time

router = APIRouter(prefix='/api/v1/tenants/{tenant_id}/voice')
IN_FLIGHT = ('dispatching', 'dispatch_uncertain', 'accepted', 'active', 'ending')
SESSION_VARIABLE = 'artioq_session'
RING_SECONDS = 120
WRAP_UP_SECONDS = 60
MAX_DISPATCH_TRIES = 3
RECONCILE_DELAYS = (60, 120, 300, 900, 1800, 3600)
PAUSING_FAILURES = {'insufficient_credits': 'provider_credit_exhausted',
                    'authentication': 'provider_access_denied', 'authorization': 'provider_access_denied'}


def utcnow():
    return datetime.now(timezone.utc)


def digest(value):
    return sha256(value.encode()).hexdigest()


# Configuration

def recipients():
    """Approved test handsets by label. The number stays in the environment and is never stored or returned."""
    entries = (item.partition('=') for item in settings().voice_test_allowlist.get_secret_value().split(','))
    return {label.strip(): number.strip() for label, _, number in entries
            if re.fullmatch(r'[A-Za-z0-9_-]{1,40}', label.strip()) and INDIAN_MOBILE.fullmatch(number.strip())}


def mask(number):
    return '+91********' + number[-2:]


def provider_options():
    config = settings()
    return dict(api_key=config.sarvam_api_key.get_secret_value(), org_id=config.sarvam_org_id,
                workspace_id=config.sarvam_workspace_id, app_id=config.sarvam_app_id,
                app_version=config.sarvam_app_version, connection_id=config.sarvam_connection_id,
                agent_phone_number=config.sarvam_agent_phone_number.get_secret_value())


def provider():
    return SarvamVoice(**provider_options())


def provider_configured():
    config = settings()
    return (config.voice_provider == 'sarvam' and all(provider_options().values())
            and len(config.sarvam_tool_auth_secret.get_secret_value()) >= 32
            and re.match(r'https://(?!localhost|127\.|\[)[^/\s]+\.[^/\s]+$', config.public_base_url) is not None)


def configuration_blockers(tenant_id):
    config = settings()
    checks = (
        ('voice_disabled', config.enable_voice),
        ('provider_disabled', config.voice_provider == 'sarvam'),
        ('provider_unconfigured', provider_configured()),
        ('entitlement_unverified', config.voice_entitlement_verified),
        ('tenant_not_authorized', bool(tenant_id) and config.voice_tenant_id == tenant_id),
        ('courier_unconfigured', config.tms_tenant_id == tenant_id and bool(config.tms_api_key.get_secret_value())),
        # Shipments carry no customer telephone number, so only approved test handsets can be called.
        ('customer_calling_unsupported', config.voice_test_mode),
    )
    return [reason for reason, passed in checks if not passed]


# Credits, in integer paise

def charge(milliseconds):
    config = settings()
    if milliseconds <= 0:
        return 0
    return (-(-milliseconds // 60_000) * config.voice_agent_paise_per_minute
            + -(-milliseconds // 30_000) * config.voice_telephony_paise_per_30s)


def maximum_charge():
    """Agent call-length limits wrap up before hanging up, so reserve one further minute."""
    return charge((settings().voice_max_call_seconds + WRAP_UP_SECONDS) * 1000)


def usage(db, tenant_id, control, now):
    """Outstanding reservations count in full until provider evidence settles them."""
    cost = func.coalesce(VoiceCall.settled_paise, VoiceCall.reserved_paise)
    base = select(func.coalesce(func.sum(cost), 0)).where(
        VoiceCall.tenant_id == tenant_id, VoiceCall.mode == 'live', VoiceCall.dispatched_at.is_not(None))
    midnight = now.astimezone(INDIA_TIME).replace(hour=0, minute=0, second=0, microsecond=0)
    observed = control.balance_observed_at if control else None
    return {'total': db.scalar(base), 'today': db.scalar(base.where(VoiceCall.dispatched_at >= midnight)),
            'since_balance': db.scalar(base.where(
                VoiceCall.settled_at.is_(None) | (VoiceCall.settled_at > observed))) if observed else 0}


def credit_blockers(db, tenant_id, control, now):
    config = settings()
    if control is None or control.paused:
        return ['paused']
    reasons = []
    spent, amount = usage(db, tenant_id, control, now), maximum_charge()
    if control.balance_paise is None or control.balance_observed_at is None:
        reasons.append('balance_unknown')
    elif control.balance_observed_at < now - timedelta(hours=config.voice_balance_max_age_hours):
        reasons.append('balance_stale')
    elif control.balance_paise - spent['since_balance'] < amount:
        reasons.append('insufficient_balance')
    elif control.balance_paise - spent['since_balance'] - amount < config.voice_renewal_reserve_paise:
        reasons.append('renewal_reserve')
    if control.renewal_at is None or control.renewal_at <= now:
        reasons.append('renewal_unconfirmed')
    if spent['total'] + amount > config.voice_total_budget_paise:
        reasons.append('total_budget')
    if spent['today'] + amount > config.voice_daily_budget_paise:
        reasons.append('daily_budget')
    return reasons


def lock_control(db, tenant_id):
    return db.scalar(select(VoiceControl).where(VoiceControl.tenant_id == tenant_id)
                     .with_for_update().execution_options(populate_existing=True))


def pause(db, tenant_id, reason):
    db.execute(update(VoiceControl).where(VoiceControl.tenant_id == tenant_id)
               .values(paused=True, pause_reason=reason, updated_at=utcnow()))


# Eligibility

def evaluate(db, conversation, shipment, recipient, control, now, call=None):
    config = settings()
    reasons = configuration_blockers(conversation.tenant_id)
    episode, ready = episode_blockers(db, conversation, shipment)
    reasons += episode
    if recipient not in recipients():
        reasons.append('recipient_not_approved')
    live = select(func.count()).select_from(VoiceCall).where(
        VoiceCall.tenant_id == conversation.tenant_id, VoiceCall.mode == 'live')
    if call is not None:
        live = live.where(VoiceCall.id != call.id)
    same = live.where(VoiceCall.conversation_id == conversation.id)
    if db.scalar(same.where(VoiceCall.status.not_in(TERMINAL))):
        reasons.append('call_already_open')
    if db.scalar(same.where(VoiceCall.dispatched_at.is_not(None))) >= config.voice_max_attempts_per_episode:
        reasons.append('attempt_limit')
    if db.scalar(live.where(VoiceCall.status.in_(IN_FLIGHT))) >= config.voice_max_concurrent_calls:
        reasons.append('concurrency_limit')
    return reasons + credit_blockers(db, conversation.tenant_id, control, now), ready


def record(db, call, shipment_id, status):
    db.add(TimelineEvent(tenant_id=call.tenant_id, shipment_id=shipment_id, event_type='voice_call',
                         metadata_json={'conversation_id': call.conversation_id, 'status': status}))


def shipment_of(db, call):
    return db.scalar(select(NDREvent.shipment_id).join(
        Conversation, Conversation.ndr_event_id == NDREvent.id).where(Conversation.id == call.conversation_id))


def finish_call(db, call, status, *, failure=None, at=None):
    call.status, call.ended_at = status, at or utcnow()
    call.failure = failure or call.failure
    call.presented_proposal_id = None
    call.outcome = call.outcome or ('unresolved' if status == 'completed' else None)
    # Stored tool replies exist only to answer provider retries during the call and can contain an address.
    db.execute(update(VoiceCallEvent).where(VoiceCallEvent.call_id == call.id).values(response=None))
    append(db, call, f'final:{status}', status)
    record(db, call, shipment_of(db, call), status)


# Durable dispatch

def claimed_job(db, claimed):
    return db.scalar(select(Job).where(Job.id == claimed.id, Job.status == 'running',
                     Job.attempts == claimed.attempts).with_for_update().execution_options(populate_existing=True))


def locked_call(db, claimed):
    return db.scalar(select(VoiceCall).where(
        VoiceCall.id == claimed.payload.get('call_id'), VoiceCall.tenant_id == claimed.tenant_id,
        VoiceCall.mode == 'live').with_for_update().execution_options(populate_existing=True))


def close_job(job):
    job.status, job.lease_until = 'completed', None


def queue_check(db, call, due):
    db.execute(insert(Job).values(
        tenant_id=call.tenant_id, kind='voice_reconcile', idempotency_key=f'voice-reconcile:{call.id}',
        payload={'call_id': call.id}, due_at=due,
    ).on_conflict_do_update(index_elements=['tenant_id', 'idempotency_key'],
                            set_={'due_at': due, 'status': 'pending', 'lease_until': None},
                            where=Job.status != 'running'))


def first_check(call):
    return call.dispatched_at + timedelta(seconds=RING_SECONDS + settings().voice_max_call_seconds + WRAP_UP_SECONDS)


def prepare_dispatch(db, claimed):
    """Recheck eligibility, reserve credits and persist intent in one transaction before any request."""
    call = db.scalar(select(VoiceCall).where(VoiceCall.id == claimed.payload.get('call_id'),
                                             VoiceCall.tenant_id == claimed.tenant_id, VoiceCall.mode == 'live'))
    episode = lock_episode(db, claimed.tenant_id, call.conversation_id) if call else None
    control = lock_control(db, claimed.tenant_id)
    job = claimed_job(db, claimed)
    if job is None:
        db.rollback()
        return None
    call = locked_call(db, claimed)
    if call is None or episode is None or call.status != 'scheduled':
        if call and call.status == 'dispatching':
            # A worker stopped after persisting intent. The request may have been sent, so it is not repeated.
            call.status, call.failure = 'dispatch_uncertain', 'worker_interrupted'
            append(db, call, 'dispatch_uncertain', 'dispatch_uncertain')
            queue_check(db, call, first_check(call))
        close_job(job)
        db.commit()
        return None
    conversation, _, shipment = episode
    now = utcnow()
    reasons, ready = evaluate(db, conversation, shipment, call.recipient_label, control, now, call)
    if reasons:
        call.blockers = reasons
        finish_call(db, call, 'blocked')
        close_job(job)
        db.commit()
        return None
    if (due := permitted_time(max(ready, now))) > now:
        call.scheduled_at = job.due_at = due
        job.status, job.lease_until, job.attempts = 'pending', None, job.attempts - 1
        db.commit()
        return None
    session, callback = token_urlsafe(32), token_urlsafe(32)
    number = recipients()[call.recipient_label]
    request = OutboundCall(
        user_phone_number=number, variables={CALL_REFERENCE: call.id, SESSION_VARIABLE: session},
        webhook_url=settings().public_base_url + '/api/v1/voice/sarvam/events',
        webhook_metadata={CALL_REFERENCE: call.id, 'callback_token': callback},
        language=LANGUAGE_NAMES.get(conversation.language, 'English'))
    call.status, call.dispatched_at = 'dispatching', now
    call.reserved_paise, call.settled_paise, call.settled_at = maximum_charge(), None, None
    call.language = conversation.language
    call.session_hash, call.callback_hash = digest(session), digest(callback)
    call.session_expires_at = first_check(call)
    db.add(VoiceCallEvent(call_id=call.id, event_key=f'reserved:{job.attempts}', kind='credit_reserved',
                          created_at=now))
    append(db, call, f'dispatching:{job.attempts}', 'dispatching')
    record(db, call, shipment.id, 'dispatching')
    db.commit()
    return request


def record_dispatch(db, claimed, *, attempt_id=None, error=None):
    control = lock_control(db, claimed.tenant_id)
    job = claimed_job(db, claimed)
    call = locked_call(db, claimed)
    waiting = call.status in {'dispatching', 'dispatch_uncertain'}
    if attempt_id:
        call.provider_call_id = call.provider_call_id or attempt_id
        if waiting:
            call.status, call.failure = 'accepted', None
            append(db, call, 'accepted', 'accepted')
        elif call.provider_call_id != attempt_id and call.status not in TERMINAL:
            call.status, call.failure = 'reconciliation_required', 'attempt_mismatch'
    elif isinstance(error, UncertainCall):
        if call.status == 'dispatching':
            call.status, call.failure = 'dispatch_uncertain', error.category
            append(db, call, 'dispatch_uncertain', 'dispatch_uncertain')
    elif waiting:
        retry = (job is not None and job.attempts < MAX_DISPATCH_TRIES
                 and error.category in {'rate_limited', 'unreachable'})
        call.reserved_paise, call.failure = 0, error.category
        if retry:
            delay = max(error.retry_after or 0, 60 * 2 ** (job.attempts - 1))
            call.status, call.dispatched_at = 'scheduled', None
            call.session_hash = call.callback_hash = call.session_expires_at = None
            call.scheduled_at = job.due_at = utcnow() + timedelta(seconds=delay)
            job.status, job.lease_until = 'pending', None
            append(db, call, f'retry:{job.attempts}', 'dispatch_retry')
            db.commit()
            return
        # The provider refused the request, so nobody was dialled and the attempt limit is not consumed.
        call.settled_paise, call.settled_at, call.dispatched_at = 0, utcnow(), None
        finish_call(db, call, 'failed')
        if control and error.category in PAUSING_FAILURES:
            pause(db, call.tenant_id, PAUSING_FAILURES[error.category])
    if call.status not in TERMINAL:
        queue_check(db, call, first_check(call))
    if job:
        close_job(job)
    db.commit()


async def dispatch_call(db, claimed):
    request = prepare_dispatch(db, claimed)
    if request is None:
        return
    try:
        async with provider() as voice:
            result = {'attempt_id': await voice.create_call(request)}
    except SarvamError as error:
        result = {'error': error}
    record_dispatch(db, claimed, **result)
    observe('voice_provider', 'degraded' if 'error' in result else 'healthy')


# Reconciliation

def settle(db, control, call, attempt, status):
    call.duration_ms = attempt.duration_ms if status == 'completed' else None
    call.settled_paise = charge(call.duration_ms) if status == 'completed' else 0
    call.settled_at = utcnow()
    ended = attempt.end_datetime
    if ended and ended.tzinfo is None:
        ended = ended.replace(tzinfo=timezone.utc)
    if control and call.settled_paise > call.reserved_paise:
        pause(db, call.tenant_id, 'reservation_exceeded')
    # Free text from the provider can contain a telephone number, so only the category is kept.
    finish_call(db, call, status, failure='provider_reported_failure' if status == 'failed' else None, at=ended)


def apply_attempts(db, control, call, attempts):
    """Return True once the call has reached a final state supported by provider evidence."""
    call.synced_at = utcnow()
    if not attempts:
        return False
    attempt = attempts[0]
    if (len(attempts) > 1 or (call.provider_call_id or attempt.attempt_id) != attempt.attempt_id
            or (call.interaction_id and attempt.interaction_id and call.interaction_id != attempt.interaction_id)):
        return review(db, call, 'provider_records_conflict')
    call.provider_call_id = attempt.attempt_id
    call.interaction_id = call.interaction_id or attempt.interaction_id
    if call.status == 'dispatch_uncertain':
        call.status, call.failure = 'accepted', None
        append(db, call, 'accepted', 'accepted')
    status = status_for(attempt)
    if status is None:
        return False
    if status != 'completed' and call.consented_at:
        return review(db, call, 'provider_records_conflict')
    settle(db, control, call, attempt, status)
    return True


def review(db, call, reason):
    """Keep the full reservation until a person resolves the call."""
    call.status, call.failure = 'reconciliation_required', reason
    append(db, call, f'review:{uid()}', 'reconciliation_required')
    record(db, call, shipment_of(db, call), 'reconciliation_required')
    return True


async def reconcile_call(db, claimed):
    call = db.scalar(select(VoiceCall).where(VoiceCall.id == claimed.payload.get('call_id'),
                                             VoiceCall.tenant_id == claimed.tenant_id, VoiceCall.mode == 'live'))
    db.rollback()
    attempts, failure = [], None
    if call and call.settled_at is None and call.dispatched_at:
        try:
            async with provider() as voice:
                attempts = await voice.find_attempts(
                    call.id, since=call.dispatched_at - timedelta(minutes=5), until=utcnow() + timedelta(minutes=1))
        except SarvamError as error:
            failure = error
        observe('voice_provider', 'degraded' if failure else 'healthy')
    control = lock_control(db, claimed.tenant_id)
    job = claimed_job(db, claimed)
    if job is None:
        db.rollback()
        return
    call = locked_call(db, claimed)
    if call and call.settled_at is None and call.status not in TERMINAL:
        done = False if failure else apply_attempts(db, control, call, attempts)
        if not done:
            call.reconcile_count += 1
            if call.reconcile_count < len(RECONCILE_DELAYS):
                delay = max(RECONCILE_DELAYS[call.reconcile_count], (failure and failure.retry_after) or 0)
                job.status, job.lease_until, job.due_at = 'pending', None, utcnow() + timedelta(seconds=delay)
                db.commit()
                return
            review(db, call, 'provider_status_unavailable')
    close_job(job)
    db.commit()


# Console API

def present(call, *, events=None):
    row = {name: getattr(call, name) for name in (
        'id', 'conversation_id', 'status', 'provider', 'provider_call_id', 'attempt_number', 'recipient_label',
        'recipient_masked', 'scheduled_at', 'dispatched_at', 'answered_at', 'ended_at', 'consented_at', 'blockers',
        'outcome', 'failure', 'language', 'duration_ms', 'reserved_paise', 'settled_paise', 'synced_at')}
    row['mode'] = 'live'
    if events is not None:
        row['events'] = [{'kind': event.kind, 'at': event.created_at} for event in events]
    return row


def live_call(db, tenant_id, call_id):
    call = db.scalar(select(VoiceCall).where(VoiceCall.id == str(call_id), VoiceCall.tenant_id == tenant_id,
                                             VoiceCall.mode == 'live').with_for_update())
    if call is None:
        raise HTTPException(404, 'Call not found')
    return call


@router.get('/status')
def voice_status(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    config, now = settings(), utcnow()
    control = db.get(VoiceControl, tenant_id)
    spent = usage(db, tenant_id, control, now)
    renewal = control.renewal_at if control else None
    return {
        'provider': config.voice_provider, 'test_mode': config.voice_test_mode,
        'blockers': configuration_blockers(tenant_id) + credit_blockers(db, tenant_id, control, now),
        'paused': control.paused if control else True,
        'pause_reason': control.pause_reason if control else 'not_enabled',
        'recorded_balance_paise': control.balance_paise if control else None,
        'balance_observed_at': control.balance_observed_at if control else None,
        'committed_since_balance_paise': spent['since_balance'], 'spent_total_paise': spent['total'],
        'spent_today_paise': spent['today'], 'total_budget_paise': config.voice_total_budget_paise,
        'daily_budget_paise': config.voice_daily_budget_paise,
        'renewal_reserve_paise': config.voice_renewal_reserve_paise, 'maximum_call_paise': maximum_charge(),
        'maximum_call_seconds': config.voice_max_call_seconds, 'renewal_at': renewal,
        'renewal_warning': renewal is None or renewal <= now + timedelta(days=7),
        'confirmation_evidence': config.voice_confirmation_evidence,
        'recipients': [{'label': label, 'masked': mask(number)} for label, number in recipients().items()]
        if config.voice_tenant_id == tenant_id else [],
        'last_synced_at': db.scalar(select(func.max(VoiceCall.synced_at)).where(
            VoiceCall.tenant_id == tenant_id, VoiceCall.mode == 'live')),
    }


class ControlUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    paused: bool | None = None
    balance_paise: int | None = Field(default=None, ge=0, le=100_000_000)
    renewal_at: AwareDatetime | None = None


@router.post('/control')
def update_control(tenant_id: str, data: ControlUpdate, user: User = Depends(current_user),
                   db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, roles=('admin',))
    now = utcnow()
    db.execute(insert(VoiceControl).values(tenant_id=tenant_id, paused=True, pause_reason='not_enabled',
                                           updated_at=now).on_conflict_do_nothing())
    control = lock_control(db, tenant_id)
    if data.balance_paise is not None:
        control.balance_paise, control.balance_observed_at = data.balance_paise, now
    if data.renewal_at is not None:
        control.renewal_at = data.renewal_at
    if data.paused is not None:
        control.paused, control.pause_reason = data.paused, 'operator' if data.paused else 'none'
    control.updated_by, control.updated_at = user.id, now
    db.commit()
    return voice_status(tenant_id, user, db)


@router.get('/eligibility/{conversation_id}')
def eligibility(tenant_id: str, conversation_id: UUID, recipient: str = '',
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    episode = lock_episode(db, tenant_id, str(conversation_id))
    if episode is None:
        raise HTTPException(404, 'Conversation not found')
    now = utcnow()
    reasons, ready = evaluate(db, episode[0], episode[2], recipient, db.get(VoiceControl, tenant_id), now)
    db.rollback()
    return {'eligible': not reasons, 'blockers': reasons,
            'earliest_at': permitted_time(max(ready, now)) if ready else None}


class ScheduleCall(BaseModel):
    model_config = ConfigDict(extra='forbid')
    conversation_id: UUID
    recipient: str = Field(pattern=r'^[A-Za-z0-9_-]{1,40}$')


@router.get('/calls')
def list_calls(tenant_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    return [present(call) for call in db.scalars(select(VoiceCall).where(
        VoiceCall.tenant_id == tenant_id, VoiceCall.mode == 'live',
    ).order_by(VoiceCall.created_at.desc()).limit(100))]


@router.get('/calls/{call_id}')
def read_call(tenant_id: str, call_id: UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db)
    call = live_call(db, tenant_id, call_id)
    return present(call, events=db.scalars(select(VoiceCallEvent).where(
        VoiceCallEvent.call_id == call.id).order_by(VoiceCallEvent.created_at, VoiceCallEvent.id)))


@router.post('/calls', status_code=201)
def schedule_call(tenant_id: str, data: ScheduleCall, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, roles=('admin',))
    episode = lock_episode(db, tenant_id, str(data.conversation_id))
    if episode is None:
        raise HTTPException(404, 'Conversation not found')
    conversation, _, shipment = episode
    now = utcnow()
    reasons, ready = evaluate(db, conversation, shipment, data.recipient, lock_control(db, tenant_id), now)
    if 'call_already_open' in reasons:
        raise HTTPException(409, {'blockers': reasons})
    number = recipients().get(data.recipient)
    call = VoiceCall(
        tenant_id=tenant_id, conversation_id=conversation.id, authorized_by=user.id, mode='live', provider='sarvam',
        status='scheduled', scheduled_at=now if reasons else permitted_time(max(ready, now)),
        recipient_label=data.recipient if number else None, recipient_masked=mask(number) if number else None,
        attempt_number=1 + (db.scalar(select(func.max(VoiceCall.attempt_number)).where(
            VoiceCall.conversation_id == conversation.id, VoiceCall.mode == 'live')) or 0))
    db.add(call)
    db.flush()
    if reasons:
        call.blockers = reasons
        finish_call(db, call, 'blocked')
        db.commit()
        raise HTTPException(409, {'blockers': reasons, 'call_id': call.id})
    append(db, call, 'scheduled', 'scheduled')
    db.add(Job(tenant_id=tenant_id, kind='voice_dispatch', idempotency_key=f'voice-dispatch:{call.id}',
               due_at=call.scheduled_at, payload={'call_id': call.id}))
    db.commit()
    return present(call)


@router.post('/calls/{call_id}/cancel')
def cancel_scheduled(tenant_id: str, call_id: UUID, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, roles=('admin',))
    call = live_call(db, tenant_id, call_id)
    if call.status != 'scheduled':
        # Sarvam documents no way to cancel or hang up an instant outbound call once it has been requested.
        raise HTTPException(409, 'Only a call that has not been dispatched can be cancelled')
    finish_call(db, call, 'cancelled')
    db.commit()
    return present(call)


class ReviewDecision(BaseModel):
    model_config = ConfigDict(extra='forbid')
    action: Literal['recheck', 'close_at_maximum_charge']


@router.post('/calls/{call_id}/review')
def review_call(tenant_id: str, call_id: UUID, data: ReviewDecision, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    require_membership(tenant_id, user, db, roles=('admin',))
    lock_control(db, tenant_id)
    call = live_call(db, tenant_id, call_id)
    if call.status not in {'dispatch_uncertain', 'reconciliation_required', 'accepted', 'ending'}:
        raise HTTPException(409, 'This call does not need review')
    if data.action == 'recheck':
        call.reconcile_count = 0
        queue_check(db, call, utcnow())
    else:
        if call.status != 'reconciliation_required':
            raise HTTPException(409, 'Provider checks are still running')
        call.settled_paise, call.settled_at = call.reserved_paise, utcnow()
        finish_call(db, call, 'failed', failure='closed_by_operator')
    db.commit()
    return present(call)
