"""Measure the conversation engine on this machine with the in-memory courier. Never a hosted or courier speed.

Run from the repository root: PYTHONPATH=backend:backend/tests python backend/evaluation/performance.py
"""
import json
import resource
import statistics
import time
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import event

from app.db import engine
from conversation_lab import laboratory

TURNS = {
    'reschedule': ['tomorrow evening', 'yes'],
    'move': ['पता पूरा बदल गया है', '14 लेक रोड', 'अलवर, राजस्थान', '301001', 'हाँ'],
    'correction': ['Address is wrong. It is Plot 4, Nehru Colony, pincode 400014', 'yes'],
    'questions': ['When will it come?', 'hmm', 'kal shaam ko', 'no', 'STOP'],
}


def summary(samples):
    ordered = sorted(samples)
    pick = lambda share: round(ordered[min(len(ordered) - 1, int(len(ordered) * share))], 1)
    return {'samples': len(ordered), 'median': round(statistics.median(ordered), 1), 'p95': pick(.95), 'p99': pick(.99)}


def play(opener, turns):
    chat, samples = opener(), []
    for words in turns:
        started = time.perf_counter()
        chat.say(words)
        samples.append((time.perf_counter() - started) * 1000)
    return samples


def main(repeats=40):
    queries = []
    event.listen(engine, 'before_cursor_execute', lambda *_: queries.append(1))
    report = {'where': 'local machine, local PostgreSQL, simulated courier'}
    with laboratory() as opener:
        play(opener, TURNS['reschedule'])
        everything, counts = [], []
        for turns in TURNS.values():
            for _ in range(repeats):
                chat = opener()
                for words in turns:
                    before, started = len(queries), time.perf_counter()
                    chat.say(words)
                    everything.append((time.perf_counter() - started) * 1000)
                    counts.append(len(queries) - before)
        report['one_at_a_time_ms'] = summary(everything)
        report['database_statements_per_turn'] = {'median': statistics.median(counts), 'most': max(counts)}
        first = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        started = time.perf_counter()
        with ThreadPoolExecutor(8) as pool:
            jobs = [turns for turns in TURNS.values() for _ in range(repeats)]
            together = [sample for samples in pool.map(lambda turns: play(opener, turns), jobs) for sample in samples]
        report['eight_at_once_ms'] = summary(together)
        report['eight_at_once_turns_per_second'] = round(len(together) / (time.perf_counter() - started), 1)
        report['peak_memory_mb'] = {'before_load': first // 1024, 'after_load': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
