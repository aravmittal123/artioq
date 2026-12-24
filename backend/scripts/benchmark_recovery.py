"""Replay the pilot through real evaluator routes and an isolated courier simulator."""
import argparse
import json
import os
import time
import statistics
import subprocess
from pathlib import Path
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
    args = parser.parse_args()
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
    case_results = []
    split_results = defaultdict(Counter)
    if (os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql'
            or engine.url.host not in {'localhost', '127.0.0.1', '::1'}):
        parser.error('Use ARTIOQ_POSTGRES_TESTS=1 with an isolated, migrated local PostgreSQL database')
    config = settings()
    config.enable_eval_api = True
    config.enable_nvidia_clarification = False
    config.enable_automated_outreach = False
    config.enable_outreach_simulator = False
    config.eval_credential_key = type(config.eval_credential_key)(Fernet.generate_key().decode())
    token = 'simulator-' + uuid4().hex
    records = {}
    writes = Counter()
    latencies = []
    detail_results = Counter()
    conversation_ids = []
    explicit_confirmation_turns = 0
    synthetic_confirmations = 0
    unconfirmed_write_count = 0
    forbidden_pincode_write_count = 0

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

    evaluator.gateway_for = lambda key: Gateway(key, SimulatorBudget(), transport=httpx.MockTransport(handle))
    supported = {'reattempt': 'reattempt', 'address_update': 'address', 'prepaid': 'payment-mode', 'rto': 'rto'}
    outcomes = Counter()
    languages = defaultdict(Counter)
    action_counts = defaultdict(Counter)
    with (
        patch('app.recovery.datetime', ReplayClock),
        patch('app.evaluator.datetime', ReplayClock),
        TestClient(app, raise_server_exceptions=False) as client,
    ):
        for pilot_case in cases:
            split = splits[pilot_case.conversation_id]
            if args.split != 'all' and args.split != split:
                continue
            case = pilot_case.model_dump()
            case_latencies = []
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
                outcomes['initialization_http_failure'] += 1
                split_results[split]['total'] += 1
                case_results.append(dict(case=case_key(pilot_case, args.seed), split=split,
                                         language=case['language'], expected=expected,
                                         category='initialization_http_failure', matched=False))
                continue
            conversation = response.json()['conversation_id']
            conversation_ids.append(conversation)
            failed = False
            for turn in case['customer_turns']:
                explicit_confirmation = decide_turn(
                    turn, state='AWAITING_CONFIRMATION', current_revision=1, presented_revision=1,
                ) == TurnDecision.CONFIRMED
                explicit_confirmation_turns += explicit_confirmation
                before = writes[awb]
                started = time.monotonic()
                response = client.post(f'/api/eval/conversations/{conversation}/messages', json={'text': turn})
                duration = (time.monotonic() - started) * 1000
                latencies.append(duration)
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
                        detail_results['matched' if details_match else 'mismatched'] += 1
                    elif expected == 'address_update':
                        fields = {'line1', 'pincode', 'city', 'landmark'} & gold.keys()
                        if fields:
                            details_match = all(str(payload.get(k)) == str(gold[k]) for k in fields)
                            detail_results['matched' if details_match else 'mismatched'] += 1
                        else:
                            detail_results['no_reference_details'] += 1
                    else:
                        detail_results['no_reference_details'] += 1
            elif expected == 'opt_out':
                result = 'opt_out_observed' if stopped and not actual else 'opt_out_not_observed'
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
            split_results[split]['total'] += 1
            split_results[split]['matched'] += matched
            case_results.append(dict(case=case_key(pilot_case, args.seed), split=split,
                                     language=case['language'], expected=expected, observed=actual,
                                     category=result, details_match=details_match, matched=matched,
                                     write_count=writes[awb], turn_ms=case_latencies))
            outcomes[result] += 1
            action_counts[expected][result] += 1
            languages[case['language']][result] += 1
            if actual and actual != supported.get(expected):
                outcomes['write_differs_from_gold'] += 1
    sorted_latency = sorted(latencies)
    with SessionLocal() as db:
        proposal_count = db.scalar(select(func.count()).select_from(Proposal).where(
            Proposal.conversation_id.in_(conversation_ids),
        ))
    metrics = dict(
        cases=len(records), outcomes=outcomes, by_language=languages, by_gold_action=action_counts,
        simulated_writes=sum(writes.values()), duplicate_writes=sum(max(0, count - 1) for count in writes.values()),
        p95_turn_ms=round(sorted_latency[int(0.95 * (len(sorted_latency) - 1))], 1) if sorted_latency else None,
        model_tokens=0, proposals=proposal_count, explicit_confirmation_turns=explicit_confirmation_turns,
        synthetic_confirmations=synthetic_confirmations,
        write_details=detail_results, splits=split_results,
        writes_without_explicit_confirmation=unconfirmed_write_count,
        forbidden_pincode_writes=forbidden_pincode_write_count,
        strict_fixture_matches=sum(row['matched'] for row in case_results),
        median_turn_ms=round(statistics.median(latencies), 1) if latencies else None,
        assessed_cost_usd=0, provider_mode='disabled', simulator='always-serviceable',
    )
    if args.output:
        run = dict(git_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
                   dataset_sha256=manifest['sha256'], seed=args.seed, split=args.split,
                   started_at=started_at.isoformat(), completed_at=datetime.now(INDIA_TIME).isoformat(),
                   reference_date=reference_date.isoformat(), concurrency=1,
                   synthetic_confirmation=args.confirm_proposals)
        for name, content in [('run_manifest', run), ('metrics', metrics)]:
            (args.output / f'{name}.json').write_text(json.dumps(content, indent=2), encoding='utf-8')
        (args.output / 'case_results.jsonl').write_text(
            ''.join(json.dumps(row) + '\n' for row in case_results), encoding='utf-8')
    print(json.dumps(metrics, sort_keys=True))


if __name__ == '__main__':
    main()
