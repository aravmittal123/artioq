from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session
from app.models import Job


def claim_due(db: Session, limit: int = 10, *, simulate_outreach: bool = False,
              reconcile: bool = False, voice_simulator: bool = False,
              voice_live: bool = False) -> list[Job]:
    now = datetime.now(timezone.utc)
    eligible = or_(Job.status == 'pending', (Job.status == 'running') & (Job.lease_until < now))
    if simulate_outreach:
        eligible = or_(eligible, (Job.kind == 'ndr_recovery') & (Job.status == 'deferred'))
    else:
        eligible = eligible & (Job.kind != 'ndr_recovery')
    if not reconcile:
        eligible = eligible & (Job.kind.not_in(('tms_reconcile', 'tms_opt_out')))
    if not voice_simulator:
        eligible = eligible & (Job.kind != 'voice_simulator')
    if not voice_live:
        eligible = eligible & Job.kind.not_in(('voice_dispatch', 'voice_reconcile'))
    jobs = list(db.scalars(select(Job).where(Job.due_at <= now, eligible).order_by(Job.due_at)
                           .limit(limit).with_for_update(skip_locked=True)))
    for job in jobs:
        job.status = 'running'
        job.attempts += 1
        job.lease_until = now + timedelta(minutes=2)
    db.commit()
    return jobs


def finish(db: Session, job: Job, success: bool, *, on_exhaustion=None):
    status = 'completed' if success else ('failed' if job.attempts >= 3 else 'pending')
    values = {'status': status, 'lease_until': None}
    if status == 'pending':
        values['due_at'] = datetime.now(timezone.utc) + timedelta(minutes=2 ** job.attempts)
    changed = db.scalar(update(Job).where(
        Job.id == job.id, Job.status == 'running', Job.attempts == job.attempts,
    ).values(**values).returning(Job.id).execution_options(synchronize_session=False))
    if changed and status == 'failed' and on_exhaustion:
        on_exhaustion(db, job)
    db.commit()
