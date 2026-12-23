from datetime import datetime, timedelta, timezone
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.models import Job


def claim_due(db: Session, limit: int = 10, *, simulate_outreach: bool = False) -> list[Job]:
    now = datetime.now(timezone.utc)
    eligible = or_(Job.status == 'pending', (Job.status == 'running') & (Job.lease_until < now))
    if simulate_outreach:
        eligible = or_(eligible, (Job.kind == 'ndr_recovery') & (Job.status == 'deferred'))
    else:
        eligible = eligible & (Job.kind != 'ndr_recovery')
    jobs = list(db.scalars(select(Job).where(Job.due_at <= now, eligible).order_by(Job.due_at)
                           .limit(limit).with_for_update(skip_locked=True)))
    for job in jobs:
        job.status = 'running'
        job.attempts += 1
        job.lease_until = now + timedelta(minutes=2)
    db.commit()
    return jobs


def finish(db: Session, job: Job, success: bool):
    job.status = 'completed' if success else ('failed' if job.attempts >= 3 else 'pending')
    job.lease_until = None
    if not success and job.status == 'pending':
        job.due_at = datetime.now(timezone.utc) + timedelta(minutes=2 ** job.attempts)
    db.commit()
