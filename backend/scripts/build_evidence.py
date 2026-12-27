"""Build the evidence file shown in the evaluation lab from saved test outputs.

It holds totals only. No pilot message, name or shipment is read into it.
Usage: python backend/scripts/build_evidence.py REPLAY_DIR INTENT_JSON JUNIT_XML...
       python backend/scripts/build_evidence.py --tests JUNIT_XML...

--tests replaces the automated rows only. The rows it replaces move to `earlier`, and every other result keeps its own
date and revision. `observed`, `adversarial`, `telegram` and `performance` are measurements written by hand, so both forms keep them.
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
    'Adversarial conversations, addresses and random checks': ('regressions', 'properties', 'address_dialogue'),
    'Language and unseen phrasing': ('unseen', 'recovery_intent', 'nvidia'), 'Guest access and workspace isolation': ('guest_demo', 'web_security', 'foundation'),
    'Telegram, with a stand-in for its servers': ('telegram',),
    'Voice, with a stand-in for Sarvam': ('voice', 'sarvam'), 'Recovery rules, web chat and brand policies': ('recovery_policy', 'customer_chat', 'web_chat', 'brand_policy'),
}

# Cases chosen from the same run because they test one skill. They are also counted in the groups above.
FOCUS = {
    'Address correction cases': (
        'test_a_complaint_never_becomes_part_of_the_street', 'test_a_landmark_keeps_the_side_it_is_on',
        'test_unserviceable_pin_is_rejected_and_then_corrected', 'test_an_unserviceable_pin_is_refused_before_any_offer',
        'test_address_dispatch_revalidates_current_eligibility', 'test_carrier_', 'test_postal_', 'test_stale_and_malformed_postal',
        'test_valid_postal_pin'),
    'Scheduling cases': (
        'test_delivery_times_in_everyday_words', 'test_named_days_and_dates_resolve_in_india_time',
        'test_the_slot_example_is_one_the_courier_accepts', 'test_future_context_resolves_kal',
        'test_a_busy_courier_is_not_reported_as_a_refused_slot', 'test_evaluator_contract_scope_and_durable_reschedule'),
}
AUTOMATED = 'docs/FINAL_EVIDENCE_REPORT.md'


def suite(id, group, title, mode, environment, cases, passed, failed, skipped, at, revision, note, document):
    return dict(id=id, group=group, title=title, mode=mode, environment=environment, cases=cases, passed=passed, failed=failed,
                skipped=skipped, at=at, revision=revision, note=note, document=document)


def junit(paths):
    """Each automated test counted once, in the first group whose name matches its file. Focus rows count some again."""
    totals = {name: [0, 0, 0, 0] for name in (*GROUPS, 'Everything else', *FOCUS)}
    for path in paths:
        for case in ElementTree.parse(path).iter('testcase'):
            name = case.get('classname', '').lower()
            group = next((title for title, words in GROUPS.items() if any(word in name for word in words)), 'Everything else')
            kinds = {child.tag for child in case}
            focus = [title for title, names in FOCUS.items() if case.get('name', '').startswith(names)]
            for row in (totals[title] for title in (group, *focus)):
                row[0] += 1
                row[2 if kinds & {'failure', 'error'} else 3 if 'skipped' in kinds else 1] += 1
    return totals


def written(path):
    return datetime.fromtimestamp(Path(path).stat().st_mtime, timezone.utc).isoformat(timespec='seconds')


def head():
    return subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, text=True).strip()


def automated(reports, revision):
    return [suite(f'auto-{number}', 'focus' if title in FOCUS else 'automated', title, 'local', 'Local PostgreSQL with stand-ins',
                  *counts, written(reports[0]), revision,
                  'Chosen from the automated tests above and counted there too.' if title in FOCUS
                  else 'Automated tests. No outside service was contacted.', AUTOMATED)
            for number, (title, counts) in enumerate(junit(reports).items(), 1) if counts[0]]


def save(evidence):
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f"{len(evidence['suites'])} rows written to {OUTPUT.relative_to(ROOT)}")


def tests_only(*reports):
    evidence = json.loads(OUTPUT.read_text(encoding='utf-8'))
    revision = head()
    old = [row for row in evidence['suites'] if row['group'] in ('automated', 'focus')]
    if any(row['revision'] != revision for row in old):
        evidence['earlier'] = [row for row in old if row['group'] == 'automated'] + evidence.get('earlier', [])
    rest = [row for row in evidence['suites'] if row not in old]
    evidence['suites'] = rest + automated(reports, revision)
    evidence |= {'generated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'revision': revision}
    save(evidence)


def main(replay, intent, *reports):
    metrics = json.loads((Path(replay) / 'metrics.json').read_text(encoding='utf-8'))
    dataset = json.loads((Path(replay) / 'dataset_validation.json').read_text(encoding='utf-8'))
    manifest = json.loads((Path(replay) / 'run_manifest.json').read_text(encoding='utf-8'))
    intents = json.loads(Path(intent).read_text(encoding='utf-8'))['results']['all']
    revision = head()
    now = datetime.now(timezone.utc).isoformat(timespec='seconds')
    before = json.loads(OUTPUT.read_text(encoding='utf-8'))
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
    suites += automated(reports, revision)
    # Hand-written rows for checks this script cannot run.
    suites += [row for row in before['suites'] if row['group'] in ('observed', 'adversarial')]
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
            'The pilot courier was simulated and accepts every valid PIN code. Real sandbox checks cover 41 evaluator conversations, one clarification request and one Telegram chat.',
            'Native Hindi and Tamil speakers have not reviewed the replies.',
            'No genuine phone call has been placed. Speech recognition and voice delay are not measured.',
            'First messages and reminders are simulated. No SMS or WhatsApp provider is connected.',
            'The genuine Telegram chat covers one new delivery slot. No Telegram test in Hindi, Hinglish or Tamil is recorded.',
            'The local speed figures leave out the network, the hosted database and the real courier. Hosted replies are slower.',
        ],
    }
    evidence |= {key: before[key] for key in ('observed', 'telegram', 'performance', 'earlier') if key in before}
    save(evidence)


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    tests_only(*sys.argv[2:]) if sys.argv[1] == '--tests' else main(*sys.argv[1:])
