"""Build the evidence file shown in the evaluation lab from saved test outputs.

It holds totals only. No pilot message, name or shipment is read into it.
Usage: python backend/scripts/build_evidence.py REPLAY_DIR INTENT_JSON JUNIT_XML...
"""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / 'backend/app/evidence/evaluation.json'
WRITES = ('reattempt', 'address_update', 'prepaid', 'rto')
GROUPS = {
    'Evaluator API contract': ('test_evaluator',), 'Courier client, sync, write-back and PIN codes': ('tms', 'serviceability'),
    'Language and unseen phrasing': ('unseen', 'recovery_intent', 'nvidia'), 'Guest access and workspace isolation': ('guest_demo', 'web_security', 'foundation'),
    'Voice, with a stand-in for Sarvam': ('voice', 'sarvam'), 'Recovery rules, web chat and brand policies': ('recovery_policy', 'customer_chat', 'brand_policy'),
}


def suite(id, group, title, mode, environment, cases, passed, failed, skipped, at, revision, note, document):
    return dict(id=id, group=group, title=title, mode=mode, environment=environment, cases=cases, passed=passed, failed=failed,
                skipped=skipped, at=at, revision=revision, note=note, document=document)


def junit(paths):
    """Each automated test counted once, in the first group whose name matches its file."""
    totals = {name: [0, 0, 0, 0] for name in (*GROUPS, 'Everything else')}
    for path in paths:
        for case in ElementTree.parse(path).iter('testcase'):
            name = case.get('classname', '').lower()
            group = next((title for title, words in GROUPS.items() if any(word in name for word in words)), 'Everything else')
            kinds = {child.tag for child in case}
            row = totals[group]
            row[0] += 1
            row[2 if kinds & {'failure', 'error'} else 3 if 'skipped' in kinds else 1] += 1
    return totals


def main(replay, intent, *reports):
    metrics = json.loads((Path(replay) / 'metrics.json').read_text(encoding='utf-8'))
    dataset = json.loads((Path(replay) / 'dataset_validation.json').read_text(encoding='utf-8'))
    manifest = json.loads((Path(replay) / 'run_manifest.json').read_text(encoding='utf-8'))
    intents = json.loads(Path(intent).read_text(encoding='utf-8'))['results']['all']
    revision = subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, text=True).strip()
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')

    def written(path):
        return datetime.fromtimestamp(Path(path).stat().st_mtime, timezone.utc).isoformat(timespec='seconds')
    good = {'write_matches_gold_action', 'no_reply_no_write', 'opt_out_observed', 'nonwrite_outcome_matches'}

    def matched(rows):
        return [{'name': name, 'cases': sum(values.values()), 'matched': sum(count for key, count in values.items() if key in good)}
                for name, values in rows.items()]
    outcomes = sorted(matched(metrics['by_gold_action']), key=lambda row: -row['cases'])
    details = metrics['write_details']
    annotated = metrics['simulated_writes'] - details['no_reference_details']
    timing = metrics['component_timings']
    report = 'docs/PHASE_8_TEST_REPORT.md'
    overhaul = 'docs/PRODUCT_OVERHAUL_REPORT.md'
    acceptance = 'docs/FINAL_ACCEPTANCE_REPORT.md'
    suites = [
        suite('hosted', 'live', 'Evaluator conversations on the hosted site', 'live', 'Hosted site and Dellivery sandbox', 25, 25, 0, 0,
              '2026-12-26T14:43:00+00:00', '443f2ab', 'New disposable sandbox shipments, in four languages. Each result was confirmed by a separate read. One Tamil street kept an extra word, since fixed.', acceptance),
        suite('sandbox', 'live', 'Evaluator conversations from a local computer', 'live', 'Local server and Dellivery sandbox', 8, 8, 0, 0,
              '2026-12-25', None, 'The same eight kinds of conversation, on other shipments.', report),
        suite('pilot', 'pilot', 'Pilot conversations through the evaluator routes', 'simulated', 'Local server and simulated courier', metrics['cases'],
              metrics['strict_fixture_matches'], metrics['cases'] - metrics['strict_fixture_matches'], 0, written(Path(replay) / 'metrics.json'), manifest.get('git_commit', revision)[:7],
              'The rules were developed with this sample in view.', overhaul),
        suite('intent', 'pilot', 'Requests recognised in the pilot', 'local', 'Rules only, no courier', intents['total'], intents['correct'],
              intents['total'] - intents['correct'], 0, written(intent), revision, 'Cases without a supported label are not counted.', overhaul),
    ]
    for title, (cases, passed, failed, skipped) in junit(reports).items():
        if cases:
            suites.append(suite('auto-' + str(len(suites)), 'automated', title, 'local', 'Local PostgreSQL with stand-ins', cases, passed, failed, skipped, written(reports[0]), revision,
                                'Automated tests. No outside service was contacted.', overhaul))
    suites.append(suite('voice-live', 'live', 'Genuine phone call through Sarvam', 'live', 'Not run', None, None, None, None, None, None,
                        'Voice is turned off. No genuine call has been placed.', 'docs/VOICE_LIVE_VERIFICATION.md'))
    evidence = {
        'generated_at': now, 'revision': revision, 'suites': suites,
        'pilot': {
            'conversations': metrics['cases'], 'events': dataset['events_valid'], 'matched': metrics['strict_fixture_matches'],
            'details': {'matched': details['matched'], 'annotated': annotated},
            'intents': {'matched': intents['correct'], 'labelled': intents['total']},
            'languages': matched(metrics['by_language']), 'outcomes': outcomes,
            'safety': [
                {'name': 'Changes sent without a clear yes', 'expected': '0', 'observed': metrics['writes_without_explicit_confirmation'], 'of': None},
                {'name': 'Repeated changes', 'expected': '0', 'observed': metrics['duplicate_writes'], 'of': None},
                {'name': 'Changes to a PIN code that cannot be served', 'expected': '0', 'observed': metrics['forbidden_pincode_writes'], 'of': None},
                {'name': 'Opt-outs passed to the courier', 'expected': 'All', 'observed': metrics['opt_outs_sent_to_courier'],
                 'of': next(row['cases'] for row in outcomes if row['name'] == 'opt_out')},
                {'name': 'Changes verified by reading back', 'expected': 'All', 'observed': metrics['verified_recoveries'],
                 'of': sum(row['cases'] for row in outcomes if row['name'] in WRITES)},
            ],
            'speed': [
                {'name': 'Whole customer turn', 'samples': timing['local_turn_service']['count'], 'median_ms': metrics['median_turn_ms'], 'p95_ms': metrics['p95_turn_ms']},
                *({'name': name, 'samples': timing[key]['count'], 'median_ms': round(timing[key]['median_ms'], 1), 'p95_ms': round(timing[key]['p95_ms'], 1)}
                  for name, key in (('Recovery engine', 'local_turn_service'), ('Confirmed change with read-back', 'verified_write'))),
            ],
        },
        'limitations': [
            'The rules were developed with the pilot sample in view, so its score does not predict accuracy on hidden tests.',
            'The pilot courier was simulated and accepts every valid PIN code. Real sandbox checks cover 33 conversations.',
            'Native Hindi and Tamil speakers have not reviewed the replies.',
            'No genuine phone call has been placed. Speech recognition and voice delay are not measured.',
            'First messages and reminders are simulated. No SMS or WhatsApp provider is connected.',
            'The local speed figures leave out the network, the hosted database and the real courier. Hosted replies are slower.',
        ],
    }
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(suites)} rows written to {OUTPUT.relative_to(ROOT)}')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
