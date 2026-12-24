"""Measure local intent classification against pilot action labels, without logging turns."""
import argparse
import json
from pathlib import Path
from collections import Counter, defaultdict

from app.recovery_intent import Intent, interpret
from pilot_evaluation import load_pilot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('pilot_zip')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    cases, manifest = load_pilot(args.pilot_zip)
    if manifest['errors']:
        parser.error('Pilot validation failed')
    supported = {intent.value for intent in Intent if intent != Intent.UNKNOWN}
    results = defaultdict(lambda: {'correct': 0, 'total': 0})
    confusion = defaultdict(Counter)
    unsupported = 0
    for case in cases:
        expected = case.gold['action']
        if expected not in supported:
            unsupported += 1
            continue
        predicted = Intent.UNKNOWN.value
        for turn in case.customer_turns:
            label = interpret(turn).primary
            if label != Intent.UNKNOWN:
                predicted = label.value
        confusion[expected][predicted] += 1
        for group in ('all', case.language):
            results[group]['total'] += 1
            results[group]['correct'] += predicted == expected
    per_label = {}
    for label in sorted(supported):
        true_positive = confusion[label][label]
        actual = sum(confusion[label].values())
        predicted = sum(counts[label] for counts in confusion.values())
        if actual:
            per_label[label] = dict(support=actual, f1=2 * true_positive / (actual + predicted))
    count = len(cases)
    payload = dict(metric='last recognized intent versus gold action', results=results,
                   unsupported_labels=unsupported, confusion_matrix=confusion, per_label=per_label,
                   macro_f1=sum(row['f1'] for row in per_label.values()) / len(per_label) if per_label else None,
                   supported_coverage=(count - unsupported) / count if count else None,
                   dataset_sha256=manifest['sha256'])
    report = json.dumps(payload, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding='utf-8')
    print(report)


if __name__ == '__main__':
    main()
