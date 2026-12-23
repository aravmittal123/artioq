"""Replay the pilot through real evaluator routes and an isolated courier simulator."""
import argparse
import json
import os
import time
import zipfile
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
    args = parser.parse_args()
    if (os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or engine.dialect.name != 'postgresql'
            or engine.url.host not in {'localhost', '127.0.0.1', '::1'}):
        parser.error('Use ARTIOQ_POSTGRES_TESTS=1 with an isolated, migrated local PostgreSQL database')
    config = settings()
    config.enable_eval_api = True
    config.enable_nvidia_clarification = False
    config.eval_credential_key = type(config.eval_credential_key)(Fernet.generate_key().decode())
    token = 'simulator-' + uuid4().hex
    records = {}
    writes = Counter()
    latencies = []
    detail_results = Counter()
    conversation_ids = []
    explicit_confirmation_turns = 0
    synthetic_confirmations = 0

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
    with zipfile.ZipFile(args.pilot_zip) as archive, TestClient(app) as client:
        for line in archive.read('sample_conversations.jsonl').splitlines():
            case = json.loads(line)
            expected = case['gold']['action']
            awb = uuid4().hex
            records[awb] = {
                'event': dict(ndr_id=awb, awb=awb, brand='Simulator', reason_code=case['reason_code'],
                              attempt_no=1, attempted_at='2026-12-23T00:00:00Z', payment_mode='COD'),
                'state': dict(awb=awb, status='OPEN', next_attempt=None, payment_mode='COD',
                              address=dict(line1='100 Test Road', city='Test City',
                                           pincode='110001', landmark='Test gate')),
            }
            response = client.post('/api/eval/conversations', json={'awb': awb, 'tms_api_key': token})
            response.raise_for_status()
            conversation = response.json()['conversation_id']
            conversation_ids.append(conversation)
            failed = False
            for turn in case['customer_turns']:
                explicit_confirmation_turns += decide_turn(
                    turn, state='AWAITING_CONFIRMATION', current_revision=1, presented_revision=1,
                ) == TurnDecision.CONFIRMED
                started = time.monotonic()
                response = client.post(f'/api/eval/conversations/{conversation}/messages', json={'text': turn})
                latencies.append((time.monotonic() - started) * 1000)
                if not response.is_success:
                    failed = True
                    break
            with SessionLocal() as db:
                stopped = db.scalar(select(Conversation.state).where(
                    Conversation.id == conversation,
                )) == 'OPTED_OUT'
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
            if failed:
                result = 'http_failure'
            elif expected in supported:
                result = 'write_matches_gold_action' if actual == supported[expected] else 'gold_write_not_observed'
                if result == 'write_matches_gold_action':
                    gold, payload = case['gold'], records[awb]['payload']
                    if expected == 'reattempt' and {'day_offset', 'slot'} <= gold.keys():
                        date = datetime.now(INDIA_TIME).date() + timedelta(days=gold['day_offset'])
                        detail_results['matched' if (payload['date'], payload['slot']) ==
                                       (date.isoformat(), gold['slot']) else 'mismatched'] += 1
                    elif expected == 'address_update':
                        fields = {'line1', 'pincode', 'city', 'landmark'} & gold.keys()
                        if fields:
                            detail_results['matched' if all(str(payload[k]) == str(gold[k])
                                                            for k in fields) else 'mismatched'] += 1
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
    print(json.dumps(dict(
        cases=len(records), outcomes=outcomes, by_language=languages, by_gold_action=action_counts,
        simulated_writes=sum(writes.values()), duplicate_writes=sum(max(0, count - 1) for count in writes.values()),
        p95_turn_ms=round(sorted_latency[int(0.95 * (len(sorted_latency) - 1))], 1) if sorted_latency else None,
        model_tokens=0, proposals=proposal_count, explicit_confirmation_turns=explicit_confirmation_turns,
        synthetic_confirmations=synthetic_confirmations,
        write_details=detail_results,
    ), sort_keys=True))


if __name__ == '__main__':
    main()
