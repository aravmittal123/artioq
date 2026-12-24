"""Score per-turn entity extraction on hand-annotated synthetic phrases."""
import json
from collections import Counter
from pathlib import Path
import sys

from app.evaluator_actions import address_edits, normalize_message
from app.recovery_intent import interpret


CASES = [
    ('en', 'Tomorrow afternoon, please', {'day_offset': 1, 'slot': 'afternoon'}),
    ('en', 'Please deliver to my new address, PIN 560001', {'pincode': '560001'}),
    ('en', 'Please change my address from 560001 to 110001', {'pincode': None}),
    ('hi', 'कृपया कल शाम को भेज दीजिए।', {'day_offset': 1, 'slot': 'evening'}),
    ('hi', 'मेरा नया पिन कोड ११०००१ है।', {'pincode': '110001'}),
    ('hinglish', 'Parso morning mein bhej do', {'day_offset': 2, 'slot': 'morning'}),
    ('hinglish', 'Kal dopahar mein bhej do', {'day_offset': 1, 'slot': 'afternoon'}),
    ('ta', 'நாளை காலை அனுப்புங்கள்', {'day_offset': 1, 'slot': 'morning'}),
    ('ta', 'புதிய முகவரி, அஞ்சல் குறியீடு ௬௦௦௦௦௧', {'pincode': '600001'}),
]


ADDRESS_CASES = [
    ('en', 'Change my address to 202 Test Lane, Delhi, 110002',
     {'line1': '202 Test Lane', 'city': 'Delhi', 'pincode': '110002'}),
    ('hi', 'नया पता: मकान २०२, दिल्ली, ११०००२',
     {'line1': 'मकान 202', 'city': 'दिल्ली', 'pincode': '110002'}),
    ('ta', 'புதிய முகவரி: 202 சாலை, சென்னை, 600001',
     {'line1': '202 சாலை', 'city': 'சென்னை', 'pincode': '600001'}),
]


def main():
    counts = Counter()
    results = []
    for number, (language, turn, expected) in enumerate(CASES, 1):
        prediction = interpret(turn)
        fields = {field: getattr(prediction, field) == value for field, value in expected.items()}
        counts.update(f'{field}_scorable' for field in expected)
        counts.update(f'{field}_correct' for field, matched in fields.items() if matched)
        results.append({'case': number, 'language': language, 'matches': fields})
    for number, (language, turn, expected) in enumerate(ADDRESS_CASES, len(CASES) + 1):
        prediction = address_edits(normalize_message(turn))
        fields = {f'address_{field}': prediction.get(field) == value for field, value in expected.items()}
        counts.update(f'{field}_scorable' for field in fields)
        counts.update(f'{field}_correct' for field, matched in fields.items() if matched)
        results.append({'case': number, 'language': language, 'matches': fields})
    report = dict(corpus='hand-annotated-synthetic', cases=len(results),
                  exact_matches=sum(all(row['matches'].values()) for row in results),
                  fields=counts, results=results)
    body = json.dumps(report, indent=2)
    if len(sys.argv) == 2:
        Path(sys.argv[1]).write_text(body, encoding='utf-8')
    print(body)


if __name__ == '__main__':
    main()
