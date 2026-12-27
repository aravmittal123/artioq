"""Time complete guest chats from outside: first message, offer, and confirmed change. The courier is simulated.

Usage: python backend/scripts/measure_guest.py BASE_URL [CONVERSATIONS] [OUTPUT_JSON]
Each workspace holds ten chats, which stays inside the demo's own limits. Guests never use the NVIDIA allowance.
"""
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

TURNS = [('en', 'Please deliver tomorrow evening.', 'Yes'), ('hi', 'कल शाम को भेज दीजिए।', 'हाँ'),
         ('hinglish', 'Kal shaam ko bhej dena.', 'Haan'), ('ta', 'நாளை மாலை அனுப்புங்கள்.', 'ஆம்')]


def main(base, conversations=8, output=None):
    timings, verified = {}, 0
    started = datetime.now(timezone.utc).isoformat(timespec='seconds')
    with httpx.Client(base_url=base, timeout=120) as client:
        def post(name, path, body):
            clock = time.perf_counter()
            response = client.post(path, json=body)
            timings.setdefault(name, []).append((time.perf_counter() - clock) * 1000)
            response.raise_for_status()
            return response.json()

        revision = client.get('/api/v1/system/info').json()['revision']
        for number in range(int(conversations)):
            if number % 10 == 0:
                client.headers.pop('Authorization', None)
                client.headers['Authorization'] = 'Bearer ' + post('Open a workspace', '/api/v1/demo/session', {})['access_token']
            language, request, agreement = TURNS[number % len(TURNS)]
            chat = post('First message', '/api/v1/demo/scenarios', {'scenario': 'unreachable', 'language': language})
            path = f"/api/v1/demo/conversations/{chat['conversation_id']}/messages"
            post('Request answered with an offer', path, {'text': request})
            verified += post('Confirmed change, read back', path, {'text': agreement})['verified'] is True
    rows = []
    for name, values in timings.items():
        values.sort()
        rows.append({'name': name, 'samples': len(values), 'median_ms': round(statistics.median(values), 1),
                     **({'p95_ms': round(values[int(.95 * (len(values) - 1))], 1)} if len(values) >= 20 else {}),
                     'max_ms': round(values[-1], 1)})
    report = {'at': started, 'revision': revision, 'conversations': int(conversations), 'verified': verified, 'rows': rows}
    if output:
        Path(output).write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(json.dumps(report, indent=1))
    raise SystemExit(verified != int(conversations))


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
