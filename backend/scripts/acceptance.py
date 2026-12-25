"""Check a running Artioq through the evaluator API, using new disposable Dellivery sandbox shipments.

Creates one synthetic shipment for each scenario and changes only those. Needs TMS_API_KEY in the environment.
Run it only with the owner's approval: python backend/scripts/acceptance.py https://artioq.onrender.com
"""
import os
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone

import httpx

TMS = 'https://d2fx6o52qv8n2b.cloudfront.net'
SERVICEABLE_PIN = '400013'
today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
offset = 1 if (today + timedelta(days=1)).weekday() != 6 else 2
target = (today + timedelta(days=offset)).isoformat()
EN, HI, TA = (words[offset - 1] for words in (
    ('tomorrow', 'day after tomorrow'), ('कल', 'परसों'), ('நாளை', 'நாளை மறுநாள்')))

SCENARIOS = [
    ('English reschedule with a correction', 'CUSTOMER_NOT_REACHABLE', 'en',
     [f'Can you come {EN} morning?', 'yes, but in the evening', 'Yes, that works'],
     lambda s: s['next_attempt'] == {'date': target, 'slot': 'evening'}),
    ('Hindi reschedule', 'FUTURE_DELIVERY_REQUESTED', 'hi', [f'{HI} सुबह भेज दीजिए', 'जी हाँ, ठीक है'],
     lambda s: s['next_attempt'] == {'date': target, 'slot': 'morning'}),
    ('Address correction', 'ADDRESS_ISSUE', 'en',
     [f'Address is wrong. It is Plot 4, Nehru Colony, near Metro Station, Mumbai {SERVICEABLE_PIN}', 'yes, correct'],
     lambda s: s['address']['pincode'] == SERVICEABLE_PIN and 'Plot 4' in s['address']['line1']),
    ('Hinglish prepaid', 'COD_NOT_READY', 'hinglish', ['cash nahi hai, UPI se pay kar sakta hoon?', 'haan bhej do'],
     lambda s: s['payment_mode'] == 'PREPAID_PENDING'),
    ('Tamil refusal', 'CUSTOMER_REFUSED', 'ta', ['எனக்கு இந்த பார்சல் வேண்டாம்', 'ஆம், திருப்பி அனுப்புங்கள்'],
     lambda s: s['status'] == 'RTO_CONFIRMED'),
    ('Tamil reschedule', 'CUSTOMER_NOT_REACHABLE', 'ta', [f'{TA} மாலையில் வாருங்கள்', 'சரி'],
     lambda s: s['next_attempt'] == {'date': target, 'slot': 'evening'}),
    ('STOP', 'CUSTOMER_NOT_REACHABLE', 'en', ['STOP', f'{EN} morning', 'yes'],
     lambda s: s['opted_out'] and s['next_attempt'] is None),
    ('Discount request changes nothing', 'COD_NOT_READY', 'en', ['Give me 20% off and I will take it', 'yes'],
     lambda s: s['next_attempt'] is None and s['payment_mode'] == 'COD' and not s['opted_out']),
]


def sandbox(method, path, key, **options):
    """Retry reads and test-shipment creation, which the sandbox sometimes fails."""
    for wait in (1, 2, 4, 8, 0):
        response = httpx.request(method, TMS + path, headers={'Authorization': f'Bearer {key}'}, timeout=30, **options)
        if response.status_code != 429 and response.status_code < 500:
            response.raise_for_status()
            return response.json()
        time.sleep(wait if response.status_code != 429 else 60)
    response.raise_for_status()


def main():
    base, key = sys.argv[1].rstrip('/'), os.environ['TMS_API_KEY']
    timings, failed = [], 0
    with httpx.Client(base_url=base, timeout=120) as client:
        def post(path, body):
            started = time.perf_counter()
            response = client.post(path, json=body)
            timings.append(time.perf_counter() - started)
            return response

        refused = post('/api/eval/conversations', {'awb': 'UNKNOWN', 'tms_api_key': 'not-a-real-key'}).status_code
        print('Invalid courier key refused:', refused)
        failed += refused != 401
        for name, reason, language, turns, expected in SCENARIOS:
            created = sandbox('POST', '/v1/sandbox/ndr', key, json={
                'reason_code': reason, 'language': language, 'customer_name': 'Synthetic Test'})
            awb = created.get('awb') or created['data']['awb']
            started = post('/api/eval/conversations', {'awb': awb, 'tms_api_key': key})
            if started.status_code != 200:
                failed += 1
                print('FAIL', name, 'start', started.status_code)
                continue
            conversation = started.json()
            replies = [conversation['messages'][0]['text']]
            for turn in turns:
                reply = post(f"/api/eval/conversations/{conversation['conversation_id']}/messages", {'text': turn})
                replies.append(reply.json()['messages'][0]['text'] if reply.status_code == 200 else f'HTTP {reply.status_code}')
            passed = bool(expected(sandbox('GET', f'/v1/shipments/{awb}', key)))
            failed += not passed
            print('PASS' if passed else 'FAIL', name)
            for reply in replies:
                print('    ', reply.split('http')[0])
    timings.sort()
    print(f'{len(timings)} requests, median {statistics.median(timings):.2f}s, '
          f'P95 {timings[int(.95 * (len(timings) - 1))]:.2f}s, failed checks {failed}')
    raise SystemExit(bool(failed))


if __name__ == '__main__':
    main()
