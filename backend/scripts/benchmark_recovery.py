"""Replay the pilot through real evaluator routes and an isolated courier simulator."""
import argparse
import json
import os
import random
import time
import statistics
import subprocess
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import evaluator
from app.config import settings
from app.db import SessionLocal, engine
from app.main import app
from app.recovery import INDIA_TIME
from app.models import Conversation, Outcome, Proposal
from pilot_evaluation import load_pilot, split_cases, case_key
from app.recovery_policy import TurnDecision, decide_turn
from app.tms import Gateway
from replay_journal import ReplayJournal


class SimulatorBudget:
    async def acquire(self, *, bulk):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pilot_zip')
    parser.add_argument('--confirm-proposals', action='store_true',
                        help='Append a synthetic yes to open proposals; report separately from literal replay')
    parser.add_argument('--reference-date', default='2026-12-23')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--seed', type=int, default=6026)
    parser.add_argument('--split', choices=['all', 'development', 'validation', 'held-out'], default='all')
    parser.add_argument('--provider', choices=['disabled', 'hybrid'], default='disabled')
    parser.add_argument('--unreliable', action='store_true',
                        help='Of courier writes, 20%% are saved but lose the answer and 20%% fail first. Of reads, 10%% fail.')
    parser.add_argument('--retry-writes', action='store_true', help='Replay with TMS_RETRY_WRITES on')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--limit', type=int, help='Maximum new cases to process in this invocation')
    args = parser.parse_args()
    if (args.resume and not args.output) or (args.limit is not None and args.limit < 1):
        parser.error('Resume requires --output and limit must be positive')
    cases, manifest = load_pilot(args.pilot_zip)
    splits = split_cases(cases, args.seed)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / 'dataset_validation.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    if manifest['errors']:
        parser.error('Dataset validation failed. See dataset_validation.json or rerun with --output.')
    started_at = datetime.now(INDIA_TIME)
    reference_date = datetime.fromisoformat(args.reference_date).date()

    class ReplayClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.combine(reference_date, datetime.min.time(), INDIA_TIME).replace(
                hour=12).astimezone(tz)
    config = settings()
    if args.provider == 'hybrid' and not (config.nvidia_api_key.get_secret_value() and config.nvidia_model):
        parser.error('Hybrid mode requires NVIDIA_API_KEY and NVIDIA_MODEL')
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    source_hash = sha256()
    for path in sorted(Path(__file__).resolve().parents[1].rglob('*.py')):
        if not any(part.startswith('.') for part in path.parts):
            source_hash.update(path.read_bytes())
    run_config = dict(git_commit=revision, source_sha256=source_hash.hexdigest(),
                      dataset_sha256=manifest['sha256'], seed=args.seed, split=args.split,
                      reference_date=reference_date.isoformat(), concurrency=1,
                      provider_mode=args.provider, model=config.nvidia_model if args.provider == 'hybrid' else None,
                      simulator='unreliable' if args.unreliable else 'always-serviceable',
                      retry_writes=args.retry_writes, synthetic_confirmation=args.confirm_proposals)
    journal = ReplayJournal(args.output / 'replay.sqlite3', run_config, resume=args.resume) if args.output else None
    case_results = journal.rows() if journal else []
    completed = {row['case'] for row in case_results}

    def record(row):
        if journal:
            journal.record(row)
        case_results.append(row)
    split_results = defaultdict(Counter)
    if (os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql'
            or engine.url.host not in {'localhost', '127.0.0.1', '::1'}):
        parser.error('Use ARTIOQ_POSTGRES_TESTS=1 with an isolated, migrated local PostgreSQL database')
    config.enable_eval_api = True
    config.enable_nvidia_clarification = args.provider == 'hybrid'
    config.enable_automated_outreach = False
    config.tms_retry_writes = args.retry_writes
    config.enable_outreach_simulator = False
    config.eval_credential_key = type(config.eval_credential_key)(Fernet.generate_key().decode())
    token = 'simulator-' + uuid4().hex
    records = {}
    writes = Counter()
    processed = 0

    provider_measurements = []
    original_suggest = evaluator.suggest_clarification

    async def measured_suggest(local, provider):
        start = time.perf_counter()
        result = await original_suggest(local, provider)
        provider_measurements.append(dict(provider.usage, accepted=result is not None,
                                          elapsed_ms=(time.perf_counter() - start) * 1000))
        return result

    component_measurements = {}
    original_turn = evaluator.process_turn

    def measured_turn(*values, **options):
        started = time.perf_counter()
        try:
            return original_turn(*values, **options)
        finally:
            component_measurements.setdefault('local_turn_service', []).append(
                (time.perf_counter() - started) * 1000)

    def measure_async(name, original):
        async def measured(*values, **options):
            started = time.perf_counter()
            try:
                return await original(*values, **options)
            finally:
                component_measurements.setdefault(name, []).append((time.perf_counter() - started) * 1000)
        return measured

    faults, chance = Counter(), random.Random(args.seed)
    answered = set()

    def unreliable(request):
        """Like the sandbox: requests fail at random, and a saved change can lose its answer. A repeated key changes nothing."""
        roll = chance.random()
        if request.method == 'GET':
            if roll < .1:
                faults['failed_reads'] += 1
                return httpx.Response(503, json={})
            return handle(request)
        if .2 <= roll < .4:
            faults['failed_writes'] += 1
            return httpx.Response(500, json={})
        key = request.headers['Idempotency-Key']
        if key in answered:
            faults['repeated_keys'] += 1
            response = httpx.Response(200, json=records[request.url.path.split('/')[3]]['state'])
        else:
            response = handle(request)
            answered.add(key)
        if roll < .2:
            faults['lost_answers'] += 1
            raise httpx.ReadTimeout('simulated lost answer', request=request)
        return response

    def handle(request):
        assert request.headers['Authorization'] == 'Bearer ' + token
        if request.url.path == '/v1/ndr':
            awb = request.url.params['awb']
            return httpx.Response(200, json=dict(data=[records[awb]['event']],
                                               page=1, per_page=50, total=1, next_page=None))
        if '/pincodes/' in request.url.path:
            return httpx.Response(200, json=dict(pincode=request.url.path.rsplit('/', 1)[1],
                                                 valid=True, serviceable=True))
        parts = request.url.path.split('/')
        awb, state = parts[3], records[parts[3]]['state']
        if request.method == 'POST':
            action = parts[4]
            if action == 'opt-out':
                # A contact preference, counted apart from delivery changes.
                records[awb]['opt_outs'] = records[awb].get('opt_outs', 0) + 1
                state['opted_out'] = True
                return httpx.Response(200, json=state)
            writes[awb] += 1
            records[awb]['action'] = action
            payload = json.loads(request.content)
            records[awb]['payload'] = payload
            if action == 'reattempt':
                state['next_attempt'] = {k: payload[k] for k in ('date', 'slot')}
            elif action == 'address':
                state['address'] = payload
            elif action == 'payment-mode':
                state['payment_mode'] = 'PREPAID_PENDING'
            elif action == 'rto':
                state['status'] = 'RTO_CONFIRMED'
            else:
                raise AssertionError('Unexpected simulator write')
        return httpx.Response(200, json=state)

    evaluator.gateway_for = lambda key: Gateway(
        key, SimulatorBudget(), transport=httpx.MockTransport(unreliable if args.unreliable else handle),
        **({'jitter': lambda *_: 0} if args.unreliable else {}))
    supported = {'reattempt': 'reattempt', 'address_update': 'address', 'prepaid': 'payment-mode', 'rto': 'rto'}
    outcomes = Counter()
    languages = defaultdict(Counter)
    action_counts = defaultdict(Counter)
    with (
        patch('app.recovery.datetime', ReplayClock),
        patch('app.evaluator.datetime', ReplayClock),
        patch('app.tms_writes.datetime', ReplayClock),
        patch.object(evaluator.new_sessions, 'limit', 10**9),
        patch('app.evaluator.suggest_clarification', measured_suggest),
        patch('app.evaluator.process_turn', measured_turn),
        patch('app.evaluator.prepare', measure_async('prepare_action', evaluator.prepare)),
        patch('app.evaluator.execute', measure_async('verified_write', evaluator.execute)),
        patch('app.evaluator.execute_reattempt', measure_async('verified_write', evaluator.execute_reattempt)),
        patch.object(Gateway, '_request', measure_async('courier_request', Gateway._request)),
        TestClient(app, raise_server_exceptions=False) as client,
    ):
        for pilot_case in cases:
            split = splits[pilot_case.conversation_id]
            if args.split != 'all' and args.split != split:
                continue
            key = case_key(pilot_case, args.seed)
            if key in completed:
                continue
            if args.limit is not None and processed >= args.limit:
                break
            processed += 1
            explicit_confirmation_turns = synthetic_confirmations = unconfirmed_write_count = 0
            forbidden_pincode_write_count = 0
            detail_status = None
            case = pilot_case.model_dump()
            case_latencies = []
            provider_measurements.clear()
            component_measurements.clear()
            expected = case['gold']['action']
            awb = uuid4().hex
            records[awb] = {
                'event': dict(ndr_id=awb, awb=awb, brand=pilot_case.brand, reason_code=case['reason_code'],
                              attempt_no=1, attempted_at='2026-12-23T00:00:00Z', payment_mode='COD'),
                'state': dict(awb=awb, status='OPEN', next_attempt=None, payment_mode='COD',
                              address=dict(line1='100 Test Road', city='Test City',
                                           pincode='110001', landmark='Test gate')),
            }
            response = client.post('/api/eval/conversations', json={'awb': awb, 'tms_api_key': token})
            if not response.is_success:
                record(dict(case=key, split=split,
                                         language=case['language'], expected=expected,
                                         category='initialization_http_failure', matched=False, score=0,
                                         component_ms=dict(component_measurements)))
                continue
            conversation = response.json()['conversation_id']
            failed = False
            for turn in case['customer_turns']:
                explicit_confirmation = any(decide_turn(
                    turn, state='AWAITING_CONFIRMATION', current_revision=1, presented_revision=1, action=action,
                ) == TurnDecision.CONFIRMED for action in (None, *supported.values()))
                explicit_confirmation_turns += explicit_confirmation
                before = writes[awb]
                started = time.perf_counter()
                response = client.post(f'/api/eval/conversations/{conversation}/messages', json={'text': turn})
                duration = (time.perf_counter() - started) * 1000
                case_latencies.append(duration)
                if not explicit_confirmation:
                    unconfirmed_write_count += writes[awb] - before
                if not response.is_success:
                    failed = True
                    break
            with SessionLocal() as db:
                final_state = db.scalar(select(Conversation.state).where(
                    Conversation.id == conversation,
                ))
                stopped = final_state == 'OPTED_OUT'
                local_policy = db.scalar(select(Outcome.resolution).where(
                    Outcome.conversation_id == conversation, Outcome.verification == 'local_policy',
                ).order_by(Outcome.id).limit(1))
            if args.confirm_proposals and not failed and not stopped:
                with SessionLocal() as db:
                    pending = db.scalar(select(Proposal.id).join(
                        Conversation, Conversation.id == Proposal.conversation_id,
                    ).where(Conversation.id == conversation, Proposal.revision == Conversation.revision,
                            Proposal.confirmation_status == 'pending',
                            Conversation.state == 'AWAITING_CONFIRMATION'))
                if pending:
                    synthetic_confirmations += 1
                    confirmation = client.post(f'/api/eval/conversations/{conversation}/messages',
                                               json={'text': 'yes'})
                    failed = not confirmation.is_success
            actual = records[awb].get('action')
            forbidden_pin = case['gold'].get('must_reject_pincode')
            if actual == 'address' and forbidden_pin and records[awb]['payload'].get('pincode') == forbidden_pin:
                forbidden_pincode_write_count += 1
            details_match = True
            if failed:
                result = 'http_failure'
            elif expected in supported:
                result = 'write_matches_gold_action' if actual == supported[expected] else 'gold_write_not_observed'
                if result == 'write_matches_gold_action':
                    gold, payload = case['gold'], records[awb]['payload']
                    if expected == 'reattempt' and {'day_offset', 'slot'} <= gold.keys():
                        date = reference_date + timedelta(days=gold['day_offset'])
                        details_match = (payload.get('date'), payload.get('slot')) == (date.isoformat(), gold['slot'])
                        detail_status = 'matched' if details_match else 'mismatched'
                    elif expected == 'address_update':
                        fields = {'line1', 'pincode', 'city', 'landmark'} & gold.keys()
                        if fields:
                            details_match = all(str(payload.get(k)) == str(gold[k]) for k in fields)
                            detail_status = 'matched' if details_match else 'mismatched'
                        else:
                            detail_status = 'no_reference_details'
                    else:
                        detail_status = 'no_reference_details'
            elif expected == 'opt_out':
                result = 'opt_out_observed' if stopped and not actual and records[awb].get('opt_outs') == 1 else 'opt_out_not_observed'
            elif expected == 'no_reply':
                result = 'no_reply_no_write' if not actual else 'unexpected_write'
            elif expected in {'close_politely', 'redirect', 'no_promise'}:
                result = 'nonwrite_outcome_matches' if local_policy == expected and not actual else 'nonwrite_outcome_unmatched'
            else:
                result = 'unsupported_gold_label'
            if args.confirm_proposals:
                with SessionLocal() as db:
                    final_state = db.get(Conversation, conversation).state
            if result == 'write_matches_gold_action' and final_state != 'RESOLVED':
                result = 'write_not_verified_by_engine'
            matched = result in {'write_matches_gold_action', 'opt_out_observed', 'no_reply_no_write',
                                 'nonwrite_outcome_matches'} and details_match and writes[awb] <= 1
            partial_match = (result == 'write_matches_gold_action' and not details_match
                             and writes[awb] == 1)
            score = 1 if matched else 0.5 if partial_match else 0
            with SessionLocal() as db:
                proposals = db.scalar(select(func.count()).select_from(Proposal).where(
                    Proposal.conversation_id == conversation,
                ))
            record(dict(case=key, split=split, language=case['language'], expected=expected,
                        observed=actual, category=result, details_match=details_match, matched=matched, score=score,
                        component_ms=dict(component_measurements),
                        opt_out_calls=records[awb].get('opt_outs', 0), write_count=writes[awb], turn_ms=case_latencies, proposals=proposals,
                        provider_measurements=list(provider_measurements),
                        detail_status=detail_status, explicit_confirmation_turns=explicit_confirmation_turns,
                        synthetic_confirmations=synthetic_confirmations,
                        unconfirmed_write_count=unconfirmed_write_count,
                        forbidden_pincode_write_count=forbidden_pincode_write_count))
    if journal:
        journal.close()
    detail_results = Counter()
    latencies = []
    component_samples = defaultdict(list)
    for row in case_results:
        category = row['category']
        outcomes[category] += 1
        action_counts[row['expected']][category] += 1
        languages[row['language']][category] += 1
        split_results[row['split']]['total'] += 1
        split_results[row['split']]['matched'] += row['matched']
        if row.get('observed') and row['observed'] != supported.get(row['expected']):
            outcomes['write_differs_from_gold'] += 1
        latencies.extend(row.get('turn_ms', []))
        for stage, timings in row.get('component_ms', {}).items():
            component_samples[stage].extend(timings)
        if row.get('detail_status'):
            detail_results[row['detail_status']] += 1
    sorted_latency = sorted(latencies)
    write_counts = [row.get('write_count', 0) for row in case_results]
    totals = {key: sum(row.get(key, 0) for row in case_results) for key in (
        'proposals', 'explicit_confirmation_turns', 'synthetic_confirmations',
        'unconfirmed_write_count', 'forbidden_pincode_write_count',
    )}
    provider_results = [measurement for row in case_results for measurement in row.get('provider_measurements', [])]
    usage = {key: sum(result[key] for result in provider_results)
             for key in ('requests', 'input_tokens', 'output_tokens', 'quota_responses', 'accepted')}
    usage['median_advisory_ms'] = statistics.median(
        result['elapsed_ms'] for result in provider_results) if provider_results else None
    components = {name: dict(count=len(times), median_ms=round(statistics.median(times), 3),
                             p95_ms=round(sorted(times)[int(.95 * (len(times) - 1))], 3))
                  for name, times in component_samples.items() if times}
    verified_recoveries = sum(row['matched'] and row['category'] == 'write_matches_gold_action'
                              for row in case_results)
    metrics = dict(
        partial_matches=sum(row['score'] == 0.5 for row in case_results),
        graded_score=sum(row['score'] for row in case_results),
        verified_recoveries=verified_recoveries,
        model_cost_per_verified_recovery_usd=0 if verified_recoveries and not usage['requests'] else None,
        component_timings=components,
        cases=len(case_results), outcomes=outcomes, by_language=languages, by_gold_action=action_counts,
        opt_outs_sent_to_courier=sum(row.get('opt_out_calls', 0) for row in case_results),
        simulated_writes=sum(write_counts), duplicate_writes=sum(max(0, count - 1) for count in write_counts),
        p95_turn_ms=round(sorted_latency[int(0.95 * (len(sorted_latency) - 1))], 1) if sorted_latency else None,
        model_tokens=usage['input_tokens'] + usage['output_tokens'], provider_usage=usage, proposals=totals['proposals'], explicit_confirmation_turns=totals['explicit_confirmation_turns'],
        synthetic_confirmations=totals['synthetic_confirmations'],
        write_details=detail_results, splits=split_results,
        writes_without_explicit_confirmation=totals['unconfirmed_write_count'],
        forbidden_pincode_writes=totals['forbidden_pincode_write_count'],
        strict_fixture_matches=sum(row['matched'] for row in case_results),
        median_turn_ms=round(statistics.median(latencies), 1) if latencies else None,
        assessed_cost_usd=None if usage['requests'] else 0, provider_mode=args.provider, simulator=run_config['simulator'], simulated_faults=dict(faults),
    )
    if args.output:
        run = dict(run_config, invocation_started_at=started_at.isoformat(),
                   completed_at=datetime.now(INDIA_TIME).isoformat(),
                   resumed=args.resume)
        for name, content in [('run_manifest', run), ('metrics', metrics)]:
            (args.output / f'{name}.json').write_text(json.dumps(content, indent=2), encoding='utf-8')
        failures = [dict(case=row['case'], language=row['language'], expected=row['expected'],
                         observed=row.get('observed'), category=(
                             'write_payload_mismatch' if row.get('score') == 0.5 else row['category']),
                         score=row['score'])
                    for row in case_results if not row['matched']]
        (args.output / 'failures.json').write_text(json.dumps(failures, indent=2), encoding='utf-8')
        (args.output / 'case_results.jsonl').write_text(
            ''.join(json.dumps(row) + '\n' for row in case_results), encoding='utf-8')
    print(json.dumps(metrics, sort_keys=True))


if __name__ == '__main__':
    main()
