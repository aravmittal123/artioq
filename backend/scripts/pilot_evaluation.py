"""Load and validate the official Dellivery pilot ZIP."""
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Literal
from zipfile import ZipFile

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.tms import Event

ACTIONS = frozenset(('reattempt', 'address_update', 'prepaid', 'rto', 'opt_out',
                     'no_reply', 'close_politely', 'redirect', 'no_promise'))


class PilotCase(BaseModel):
    model_config = ConfigDict(strict=True, extra='ignore')
    conversation_id: str = Field(min_length=1)
    reason_code: str = Field(min_length=1)
    language: Literal['en', 'hi', 'hinglish', 'ta']
    brand: str = Field(min_length=1)
    city: str = Field(min_length=1)
    customer_turns: list[str]
    gold: dict


def case_key(case, seed):
    return hashlib.sha256(f'{seed}:{case.conversation_id}'.encode()).hexdigest()


def split_cases(cases, seed):
    strata = {}
    for case in cases:
        strata.setdefault((case.language, case.gold['action']), []).append(case)
    splits = {}
    for members in strata.values():
        members.sort(key=lambda case: case_key(case, seed))
        test = round(len(members) / 5)
        validation = round((len(members) - test) / 4)
        for index, case in enumerate(members):
            splits[case.conversation_id] = (
                'held-out' if index < test else 'validation' if index < test + validation else 'development'
            )
    return splits


def valid_gold_details(gold):
    if 'day_offset' in gold or 'slot' in gold:
        if type(gold.get('day_offset')) is not int or gold.get('slot') not in ('morning', 'afternoon', 'evening'):
            return False
    for field in ('line1', 'city', 'landmark', 'pincode'):
        if field in gold and not isinstance(gold[field], str):
            return False
    if 'pincode' in gold and (len(gold['pincode']) != 6 or not gold['pincode'].isascii()
                              or not gold['pincode'].isdigit()):
        return False
    return gold.get('must_reject_pincode') is None or isinstance(gold['must_reject_pincode'], str)


def load_pilot(path):
    path = Path(path)
    cases, errors, seen = [], [], set()
    files = {}
    with ZipFile(path) as archive:
        for entry in archive.infolist():
            contents = archive.read(entry)
            files[entry.filename] = {
                'bytes': len(contents), 'sha256': hashlib.sha256(contents).hexdigest(),
            }
        lines = archive.read('sample_conversations.jsonl').splitlines()
        events = archive.read('ndr_events.jsonl').splitlines()
        for number, line in enumerate(lines, start=1):
            try:
                case = PilotCase.model_validate(json.loads(line.decode('utf-8')))
            except (ValidationError, ValueError):
                errors.append({'line': number, 'issue': 'invalid_record'})
                continue
            action = case.gold.get('action')
            if not isinstance(action, str) or action not in ACTIONS:
                errors.append({'line': number, 'issue': 'unknown_or_missing_gold'})
            elif not valid_gold_details(case.gold):
                errors.append({'line': number, 'issue': 'malformed_gold_details'})
            elif case.conversation_id in seen:
                errors.append({'line': number, 'issue': 'duplicate_identifier'})
            elif (not case.customer_turns and action != 'no_reply'
                  or any(not turn.strip() for turn in case.customer_turns)):
                errors.append({'line': number, 'issue': 'invalid_turns'})
            else:
                seen.add(case.conversation_id)
                cases.append(case)
        event_ids = set()
        for number, line in enumerate(events, start=1):
            try:
                event = Event.model_validate_json(line)
                event_id = event.ndr_id
                if event_id in event_ids:
                    raise ValueError
                event_ids.add(event_id)
            except (ValueError, KeyError, TypeError):
                errors.append({'event_line': number, 'issue': 'invalid_or_duplicate_event'})
    manifest = {
        'source': 'Dellivery competition pilot pack', 'archive': path.name,
        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'files': files,
        'conversations_discovered': len(lines), 'conversations_valid': len(cases),
        'events_discovered': len(events), 'events_valid': len(event_ids),
        'errors': errors, 'languages': dict(Counter(case.language for case in cases)),
        'annotation_limits': ['no conversation-to-shipment key', 'no per-turn timestamps',
                              'no per-turn intent or entity labels'],
    }
    return cases, manifest
