"""Public product status and committed evaluation evidence. No tenant, customer, account or secret is returned."""
import json
import os
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db

router = APIRouter(prefix='/api/v1/system')
EVIDENCE = Path(__file__).with_name('evidence') / 'evaluation.json'


@lru_cache
def read_evidence():
    return json.loads(EVIDENCE.read_text(encoding='utf-8'))


@router.get('/evidence')
def evidence():
    return read_evidence()


def courier_state(configured, interval, row):
    """Explain the sync from what was observed. A first scan in progress is not a fault."""
    if not configured:
        return 'disabled'
    if row is None or not (row['last_batch_success'] or row['last_batch_failure']):
        return 'not_observed'
    success, failure = row['last_batch_success'], row['last_batch_failure']
    if failure and (not success or failure >= success):
        return 'degraded'
    if interval and row['success_age'] > max(3600, 4 * interval):
        return 'stale'
    return 'healthy' if row['last_scan'] else 'synchronizing'


def courier_report(db, tenant_id, configured):
    config = settings()
    row = db.execute(text("""SELECT h.last_batch_success, h.last_batch_failure, h.requests, h.latency_ms, h.rate_limited,
            h.server_errors, h.retries, h.duplicates, c.next_page, c.last_success AS last_scan,
            extract(epoch FROM now() - h.last_batch_success)::float8 AS success_age
        FROM (SELECT CAST(:tenant AS varchar) AS tenant_id) t LEFT JOIN tms_health h USING (tenant_id)
        LEFT JOIN tms_checkpoints c USING (tenant_id)"""), {'tenant': tenant_id}).mappings().one()
    state = courier_state(configured, config.tms_sync_interval_seconds, row)
    requests = row['requests'] or 0
    return {'state': state, 'last_batch_success': row['last_batch_success'], 'last_batch_failure': row['last_batch_failure'],
            'last_completed_scan': row['last_scan'], 'next_page': row['next_page'],
            'requests': row['requests'], 'retries': row['retries'], 'rate_limited': row['rate_limited'],
            'server_errors': row['server_errors'],
            'average_latency_ms': round(row['latency_ms'] / requests) if requests else None}


@router.get('/status')
def status(db: Session = Depends(get_db)):
    config = settings()
    observed = {row['component']: dict(row) for row in db.execute(text("""SELECT component, status, observed_at,
        observed_at < clock_timestamp() - interval '40 minutes' AS stale FROM console_health""")).mappings()}

    def component(name, configured=True):
        row = observed.get(name)
        state = ('disabled' if not configured else 'not_observed' if row is None else 'stale' if row['stale'] else row['status'])
        return {'state': state, 'observed_at': row['observed_at'] if row else None}

    linked = bool(config.tms_tenant_id and config.tms_api_key.get_secret_value())
    voice_ready = config.enable_voice and config.voice_provider == 'sarvam'
    return {
        'revision': os.environ.get('RENDER_GIT_COMMIT', 'local')[:7], 'environment': config.app_env,
        'courier': courier_report(db, config.tms_tenant_id, linked),
        'database': {'state': 'healthy'},  # This answer needed a query.
        'jobs': component('job_runner'),
        'ai': component('ai_clarification', bool(config.enable_nvidia_clarification and config.nvidia_model
                                                 and config.nvidia_api_key.get_secret_value())),
        'web_chat': {'state': 'configured'},
        'telegram': (component('telegram') if config.enable_telegram else {'state': 'disabled'}),
        'voice': {'state': 'configured' if voice_ready else 'disabled'},
        'outreach': {'state': 'simulated' if config.enable_outreach_simulator else 'disabled'},
        'evaluator_api': {'state': 'configured' if config.enable_eval_api else 'disabled'},
        'guest_demo': {'state': 'configured' if config.enable_guest_demo else 'disabled'},
    }
