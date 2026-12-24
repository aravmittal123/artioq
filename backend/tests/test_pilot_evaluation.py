import json
from zipfile import ZipFile

from scripts.pilot_evaluation import load_pilot, split_cases


def test_pilot_validation_reports_bad_records_without_exposing_text(tmp_path):
    path = tmp_path / 'pilot.zip'
    row = dict(conversation_id='fixture', reason_code='CUSTOMER_NOT_REACHABLE',
               language='ta', brand='Synthetic', city='Test City',
               customer_turns=['நாளை காலை'], gold={'action': 'reattempt'})
    missing_gold = {key: value for key, value in row.items() if key != 'gold'}
    with ZipFile(path, 'w') as archive:
        archive.writestr('sample_conversations.jsonl', b'\n'.join([
            json.dumps(row, ensure_ascii=False).encode(),
            json.dumps(row).encode(), b'\xff', json.dumps(missing_gold).encode(),
        ]))
        archive.writestr('ndr_events.jsonl', json.dumps(dict(
            ndr_id='event', awb='test', brand='Synthetic', reason_code='CUSTOMER_NOT_REACHABLE',
            attempt_no=1, attempted_at='2026-12-23T00:00:00Z',
        )))
    cases, manifest = load_pilot(path)
    assert len(cases) == manifest['conversations_valid'] == 1
    assert manifest['conversations_discovered'] == 4
    assert manifest['events_valid'] == 1
    assert [error['issue'] for error in manifest['errors']] == [
        'duplicate_identifier', 'invalid_record', 'invalid_record',
    ]
    assert row['customer_turns'][0] not in json.dumps(manifest, ensure_ascii=False)
    assert len(manifest['sha256']) == 64
    fixtures = [cases[0].model_copy(update={'conversation_id': str(index)}) for index in range(10)]
    assert split_cases(fixtures, 6026) == split_cases(reversed(fixtures), 6026)
    assert set(split_cases(fixtures, 6026).values()) == {'development', 'validation', 'held-out'}
