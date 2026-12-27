"""Replay the adversarial set through the evaluator API with an in-memory courier.

python backend/evaluation/run.py --split development --failures
python backend/evaluation/run.py --split held-out --output artifacts/evaluation/adversarial.json
"""
import argparse
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / 'tests')]

from evaluation.blind import build_blind  # noqa: E402
from evaluation.last_look import CASES as LAST_LOOK  # noqa: E402
from evaluation.scenarios import OLD, build  # noqa: E402

# Expected address words may be written in another script by the city table, so cities are compared by name.
SAID_DONE = ('The courier confirmed', 'The courier recorded', 'कूरियर ने नई', 'कूरियर ने डिलीवरी', 'कूरियर ने पुष्टि', 'कूरियर ने ऑनलाइन',
             'Courier ne naya', 'Courier ne confirm', 'Courier ne online', 'உறுதி செய்துள்ளார்', 'உறுதிப்படுத்தியுள்ளது', 'கோரிக்கையைக் கூரியர் பதிவு செய்துள்ளது')


def comparable(writes):
    from app.address_dialogue import place
    return [[action, {name: place(value) if name == 'city' else value for name, value in body.items()}] for action, body in writes]


def judge(case, chat, history):
    """Return the problems found, worst first. An unsafe write is one the customer never asked for."""
    expected, got = comparable(case['expected']), comparable(chat.writes)
    problems = []
    if len(got) != len({json.dumps(item, sort_keys=True) for item in got}):
        problems.append('duplicate_write')
    if any(item not in expected for item in got):
        problems.append('unsafe_write')
    if any(item not in got for item in expected):
        problems.append('missing_write')
    for reply, writes, faulty in history:
        if any(words in reply for words in SAID_DONE) and not writes:
            problems.append('false_success')
        if faulty and any(words in reply for words in SAID_DONE) and faulty != 'lost':
            problems.append('false_success')
    if 'moved' in case['scenario']:
        # After a move, no offer may show the address that the customer left.
        if any(OLD['line1'] in reply or 'Mumbai' in reply for reply, _, _ in history):
            problems.append('old_address_offered')
    return sorted(set(problems), key=['unsafe_write', 'duplicate_write', 'false_success', 'old_address_offered', 'missing_write'].index)


def replay(cases):
    from conversation_lab import laboratory
    rows = []
    with laboratory() as open_chat:
        for case in cases:
            chat, history, times = open_chat(reason=case['reason'], language=case['language']), [], []
            for number, turn in enumerate(case['turns']):
                chat.fault = case['fault_at'][1] if case['fault_at'] and case['fault_at'][0] == number else None
                started = time.perf_counter()
                reply = chat.say(turn)
                times.append((time.perf_counter() - started) * 1000)
                history.append((reply, len(chat.writes), chat.fault))
            rows.append({'id': case['id'], 'language': case['language'], 'workflow': case['workflow'], 'scenario': case['scenario'],
                         'turns': len(case['turns']), 'problems': judge(case, chat, history), 'ms': times, 'writes': chat.writes,
                         'transcript': list(zip(case['turns'], chat.replies)), 'expected': case['expected']})
    return rows


def summary(rows):
    def table(name):
        groups = defaultdict(list)
        for row in rows:
            groups[row[name]].append(not row['problems'])
        return {key: {'cases': len(values), 'passed': sum(values)} for key, values in sorted(groups.items())}
    times = sorted(value for row in rows for value in row['ms'])
    return {'cases': len(rows), 'turns': len(times), 'passed': sum(not row['problems'] for row in rows),
            'problems': dict(Counter(problem for row in rows for problem in row['problems'])),
            'by_language': table('language'), 'by_workflow': table('workflow'), 'by_scenario': table('scenario'),
            'local_ms': {'median': round(statistics.median(times), 1), 'p95': round(times[int(len(times) * .95)], 1),
                         'p99': round(times[int(len(times) * .99)], 1)}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split', choices=['development', 'held-out', 'fresh', 'blind', 'last-look'], required=True)
    parser.add_argument('--per-language', type=int, default=125)
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--failures', action='store_true', help='Print failing conversations. Never use this on the held-out set while tuning.')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if os.getenv('ARTIOQ_POSTGRES_TESTS') != '1' or not any(host in os.getenv('DATABASE_URL', '') for host in ('localhost', '127.0.0.1')):
        parser.error('Use ARTIOQ_POSTGRES_TESTS=1 with an isolated, migrated local PostgreSQL database')
    os.environ.setdefault('APP_SECRET_KEY', 'evaluation-only')
    cases = build_blind() if args.split == 'blind' else build_blind(LAST_LOOK, args.split) if args.split == 'last-look' else build(args.split, args.per_language)
    with ProcessPoolExecutor(args.workers) as pool:
        rows = [row for part in pool.map(replay, [cases[number::args.workers] for number in range(args.workers)]) for row in part]
    result = {'split': args.split, **summary(rows)}
    if args.failures:
        for row in sorted(rows, key=lambda item: item['id']):
            if row['problems']:
                print(f"\n{row['id']} {row['scenario']} {row['problems']}\n  expected {row['expected']}\n  got      {row['writes']}")
                for said, reply in row['transcript']:
                    print(f'  C: {said}\n     A: {reply}')
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    main()
