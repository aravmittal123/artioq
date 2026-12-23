"""Measure local intent classification against pilot action labels, without logging turns."""
import argparse
import json
import zipfile
from collections import defaultdict

from app.recovery_intent import Intent, interpret


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('pilot_zip')
    args = parser.parse_args()
    results = defaultdict(lambda: {'correct': 0, 'total': 0})
    unsupported = 0
    with zipfile.ZipFile(args.pilot_zip) as archive:
        for line in archive.read('sample_conversations.jsonl').splitlines():
            row = json.loads(line)
            expected = row['gold']['action']
            if expected not in {intent.value for intent in Intent if intent != Intent.UNKNOWN}:
                unsupported += 1
                continue
            predictions = [interpret(turn).primary for turn in row['customer_turns']]
            active = [prediction for prediction in predictions if prediction != Intent.UNKNOWN]
            correct = bool(active and active[-1] == expected)
            for group in ('all', row['language']):
                results[group]['total'] += 1
                results[group]['correct'] += correct
    print(json.dumps({'metric': 'last recognized intent versus gold action',
                      'results': results, 'unsupported_labels': unsupported}, sort_keys=True))


if __name__ == '__main__':
    main()
