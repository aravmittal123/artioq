import asyncio
import json
import logging
import signal
from threading import Event
import time
from sqlalchemy.exc import SQLAlchemyError
from app.config import settings
from app.console_health import observe
from app.db import SessionLocal
from app.jobs import claim_due, finish
from app.recovery_outreach import simulate_first_contact, simulate_reminder
from app.tms import TMSError
from app.voice_live import dispatch_call, provider_configured, reconcile_call
from app.voice_simulator import enabled as voice_simulator_enabled, run_scheduled_call
from app.tms_sync import sync_configured_tenant
from app.tms_reconciliation import reconcile_operation, record_exhausted_reconciliation

logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')


def run_batch():
    completed = 0
    failed = 0
    with SessionLocal() as db:
        config = settings()
        voice_live = provider_configured()
        # Keep a courier or voice batch shorter than the persistent two-minute claim lease.
        for job in claim_due(db, limit=1 if config.enable_tms_reconciliation or voice_live else 10,
                             simulate_outreach=config.enable_outreach_simulator,
                             reconcile=config.enable_tms_reconciliation, voice_simulator=voice_simulator_enabled(),
                             voice_live=voice_live):
            if job.kind == 'heartbeat':
                finish(db, job, True)
                completed += 1
            elif job.kind == 'recovery_reminder':
                simulate_reminder(db, job)
                completed += 1
            elif job.kind == 'ndr_recovery':
                simulate_first_contact(db, job)
                completed += 1
            elif job.kind == 'voice_simulator':
                run_scheduled_call(db, job)
                completed += 1
            elif job.kind in {'voice_dispatch', 'voice_reconcile'}:
                handler = dispatch_call if job.kind == 'voice_dispatch' else reconcile_call
                asyncio.run(handler(db, job))
                completed += 1
            elif job.kind == 'tms_reconcile':
                try:
                    success = asyncio.run(reconcile_operation(job.tenant_id, job.payload))
                except TMSError as error:
                    logging.warning('TMS reconciliation deferred: %s', error.category)
                    success = False
                finish(db, job, success, on_exhaustion=record_exhausted_reconciliation)
                completed += int(success)
                failed += int(not success)
            else:
                logging.warning('No handler for job %s', job.id)
                finish(db, job, False)
                failed += 1
    observe('job_runner', 'degraded' if failed else 'healthy')
    return {'completed': completed, 'failed': failed}


def run():
    stopping = Event()

    def stop(*_):
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    interval = settings().tms_sync_interval_seconds
    next_sync = time.monotonic()
    while not stopping.is_set():
        run_batch()
        if not stopping.is_set() and interval and time.monotonic() >= next_sync:
            run_tms_batch()
            next_sync = time.monotonic() + interval
        stopping.wait(2)


def run_tms_batch():
    logger = logging.getLogger(__name__)
    fields = {'event': 'tms_sync_batch'}
    started = time.monotonic()
    try:
        fields.update(asyncio.run(sync_configured_tenant()), status='success')
    except TMSError as error:
        fields.update(status='failed', category=error.category)
    except SQLAlchemyError:
        fields.update(status='failed', category='database')
    fields['duration_ms'] = round((time.monotonic() - started) * 1000)
    logger.log(logging.INFO if fields['status'] == 'success' else logging.WARNING,
               '%s', json.dumps(fields))


if __name__ == '__main__':
    run()
