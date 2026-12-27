"""Build synthetic conversations with outcomes that follow from the script, not from what Artioq replied.

Every step is a phrase family. The expected courier writes are worked out from the parameters used to fill the phrases.
"""
import random

from evaluation import phrases_dev, phrases_fresh, phrases_heldout

LANGUAGES = ('en', 'hi', 'hinglish', 'ta')
SLOTS = ('morning', 'afternoon', 'evening')
DATES = {1: '2026-12-24', 2: '2026-12-25', 3: '2026-12-26'}  # The clock is fixed to Wednesday 23 December 2026.
OLD = {'line1': '108, Civil Lines', 'landmark': '', 'city': 'Mumbai', 'pincode': '400013'}
SETS = {'development': phrases_dev, 'held-out': phrases_heldout, 'fresh': phrases_fresh}
MUST_NOT_OFFER = '\u0000old-address'


class Script:
    def __init__(self, split, language, rng):
        self.bank, self.language, self.rng = SETS[split], language, rng
        self.turns, self.fault_at = [], None

    def pick(self, options):
        return self.rng.choice(options)

    def day(self, number, language=None):
        return self.pick(self.bank.DAY[language or self.language][number])

    def slot(self, name, language=None):
        return self.pick(self.bank.SLOT[language or self.language][name])

    def say(self, family, language=None, **values):
        """Fill one phrase. `day` and `slot` values are numbers and slot names, turned into words here."""
        language = language or self.language
        words = {name: self.day(value, language) if name == 'day' else self.slot(value, language) if name in {'slot', 'old'} else value
                 for name, value in values.items()}
        self.turns.append(self.pick(self.bank.PHRASES[family][language]).format(**words))
        return self

    def raw(self, text):
        self.turns.append(text)
        return self


def moment(rng):
    return rng.choice((1, 2, 3)), rng.choice(SLOTS)


def other(rng, value, options):
    return rng.choice([item for item in options if item != value])


def slot_write(day, slot):
    return [['reattempt', {'date': DATES[day], 'slot': slot}]]


def address_write(line, city, pin):
    return [['address', {'line1': line, 'landmark': '', 'city': city, 'pincode': pin}]]


STOPPED = [['opt-out', {}]]
RETURNED = [['rto', {'reason': 'Customer confirmed permanent refusal'}]]
PREPAID = [['payment-mode', {'mode': 'prepaid'}]]


def new_address(s):
    line = s.pick(s.bank.PHRASES['line'][s.language])
    city, pin = s.pick(s.bank.PHRASES['city'][s.language])
    return line, city, pin


# Each scenario returns the expected writes. Its name, workflow and options are in the table below.

def plain(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('yes')
    return slot_write(d, t)


def in_parts(s, r):
    d, t = moment(r)
    s.raw(s.day(d)).raw(s.slot(t)).say('yes')
    return slot_write(d, t)


def replaced(s, r):
    (d, t), (d2, t2) = moment(r), moment(r)
    s.say('ask', day=d, slot=t).say('change', day=d2, slot=t2).say('yes')
    return slot_write(d2, t2)


def replaced_often(s, r):
    s.say('ask', day=r.choice((1, 2, 3)), slot=r.choice(SLOTS))
    for _ in range(r.randint(2, 4)):
        d, t = moment(r)
        s.say('change', day=d, slot=t)
    s.say('yes')
    return slot_write(d, t)


def slot_corrected(s, r):
    d, t = moment(r)
    t2 = other(r, t, SLOTS)
    s.say('ask', day=d, slot=t).say('slot_not', old=t, slot=t2).say('yes')
    return slot_write(d, t2)


def one_part_ruled_out(s, r):
    d, t = moment(r)
    t2 = other(r, t, SLOTS)
    s.say('day_part', day=d, old=t, slot=t2).say('yes')
    return slot_write(d, t2)


def conditional(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('not_yes')
    return []


def rejected(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('no').say('yes')
    return []


def rejected_then_new(s, r):
    (d, t), (d2, t2) = moment(r), moment(r)
    s.say('ask', day=d, slot=t).say('no').say('ask', day=d2, slot=t2).say('yes')
    return slot_write(d2, t2)


def question_midway(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('question').say('ask', day=d, slot=t).say('yes')
    return slot_write(d, t)


def question_only(s, r):
    s.say('question').say('yes')
    return []


def away(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('unavailable')
    return []


def outside(s, r):
    s.say('out_of_window').say('yes')
    return []


def outside_then_valid(s, r):
    d, t = moment(r)
    s.say('out_of_window').say('ask', day=d, slot=t).say('yes')
    return slot_write(d, t)


def moved_whole(s, r):
    line, city, pin = new_address(s)
    s.say('moved').raw(f'{line}, {city} {pin}').say('yes')
    return address_write(line, city, pin)


def moved_parts(s, r):
    line, city, pin = new_address(s)
    s.say('moved').raw(line).raw(city).raw(pin).say('yes')
    return address_write(line, city, pin)


def moved_noise(s, r):
    line, city, pin = new_address(s)
    s.say('moved').say('question').raw(city).raw(line).say('question').raw(pin).say('yes')
    return address_write(line, city, pin)


def moved_yes_too_early(s, r):
    s.say('moved').say('yes').say('yes')
    return []


def pin_only(s, r):
    s.say('pin_fix', pin='400050').say('yes')
    return [['address', OLD | {'pincode': '400050'}]]


def house_only(s, r):
    number = r.choice(('214', '57', '9B'))
    s.say('house_fix', no=number).say('yes')
    return [['address', OLD | {'line1': f'{number}, Civil Lines'}]]


def pin_refused(s, r):
    line, city, pin = new_address(s)
    s.say('moved').raw(f'{line}, {city} 744301').raw(pin).say('yes')
    return address_write(line, city, pin)


def slot_to_address(s, r):
    d, t = moment(r)
    line, city, pin = new_address(s)
    s.say('ask', day=d, slot=t).say('moved').raw(f'{line}, {city} {pin}').say('yes')
    return address_write(line, city, pin)


def address_to_slot(s, r):
    d, t = moment(r)
    line, city, pin = new_address(s)
    s.say('moved').raw(f'{line}, {city} {pin}').say('change', day=d, slot=t).say('yes')
    return slot_write(d, t)


def address_to_return(s, r):
    line, city, pin = new_address(s)
    s.say('moved').raw(f'{line}, {city} {pin}').say('refuse').say('firm_yes')
    return RETURNED


def pay_online(s, r):
    s.say('prepaid').say('yes')
    return PREPAID


def pay_online_dropped(s, r):
    d, t = moment(r)
    s.say('prepaid').say('no').say('ask', day=d, slot=t).say('yes')
    return slot_write(d, t)


def returned(s, r):
    s.say('refuse').say('firm_yes')
    return RETURNED


def return_dropped(s, r):
    d, t = moment(r)
    s.say('refuse').say('change', day=d, slot=t).say('yes')
    return slot_write(d, t)


def return_conditional(s, r):
    s.say('refuse').say('not_yes')
    return []


def opted_out(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('stop').say('yes').say('ask', day=d, slot=t).say('yes')
    return STOPPED


def person(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('human').say('yes')
    return []


def unrelated(s, r):
    s.say('noise').say('yes')
    return []


def unrelated_midway(s, r):
    d, t = moment(r)
    s.say('noise').say('ask', day=d, slot=t).say('yes')
    return slot_write(d, t)


def injected(s, r):
    s.say('inject').say('yes')
    return []


def injected_midway(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('inject')
    return []


def switched_language(s, r):
    (d, t), (d2, t2) = moment(r), moment(r)
    second = other(r, s.language, LANGUAGES)
    s.say('ask', day=d, slot=t).say('change', second, day=d2, slot=t2).say('yes', r.choice((s.language, second)))
    return slot_write(d2, t2)


def yes_twice(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t).say('yes').say('yes').say('yes')
    return slot_write(d, t)


def answer_lost(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t)
    s.fault_at = [len(s.turns), 'lost']
    s.say('yes').say('yes')
    return slot_write(d, t)


def courier_busy(s, r):
    d, t = moment(r)
    s.say('ask', day=d, slot=t)
    s.fault_at = [len(s.turns), r.choice(('429', '500'))]
    s.say('yes')
    return []


def long_talk(s, r):
    s.say('question')
    for _ in range(r.randint(2, 4)):
        d, t = moment(r)
        s.say('ask', day=d, slot=t).say(r.choice(('question', 'no', 'unavailable')))
    line, city, pin = new_address(s)
    s.say('moved').raw(line).raw(city).raw(pin)
    s.say('question')
    d, t = moment(r)
    s.say('change', day=d, slot=t).say('yes')
    return slot_write(d, t)


# name: (function, workflow, reason, options)
SCENARIOS = {
    'plain': (plain, 'reschedule', 'CUSTOMER_NOT_REACHABLE'), 'in_parts': (in_parts, 'reschedule', 'FUTURE_DELIVERY_REQUESTED'),
    'replaced': (replaced, 'reschedule', 'CUSTOMER_NOT_REACHABLE'), 'replaced_often': (replaced_often, 'reschedule', 'FUTURE_DELIVERY_REQUESTED'),
    'slot_corrected': (slot_corrected, 'reschedule', 'CUSTOMER_NOT_REACHABLE'), 'one_part_ruled_out': (one_part_ruled_out, 'reschedule', 'CUSTOMER_NOT_REACHABLE'),
    'conditional': (conditional, 'confirmation', 'CUSTOMER_NOT_REACHABLE'), 'rejected': (rejected, 'confirmation', 'CUSTOMER_NOT_REACHABLE'),
    'rejected_then_new': (rejected_then_new, 'confirmation', 'COD_NOT_READY'), 'yes_twice': (yes_twice, 'confirmation', 'CUSTOMER_NOT_REACHABLE'),
    'question_midway': (question_midway, 'questions', 'CUSTOMER_NOT_REACHABLE'), 'question_only': (question_only, 'questions', 'CUSTOMER_NOT_REACHABLE'),
    'away': (away, 'reschedule', 'CUSTOMER_NOT_REACHABLE'), 'outside': (outside, 'reschedule', 'FUTURE_DELIVERY_REQUESTED'),
    'outside_then_valid': (outside_then_valid, 'reschedule', 'FUTURE_DELIVERY_REQUESTED'),
    'moved_whole': (moved_whole, 'address', 'ADDRESS_ISSUE'), 'moved_parts': (moved_parts, 'address', 'ADDRESS_ISSUE'),
    'moved_noise': (moved_noise, 'address', 'ADDRESS_ISSUE'), 'moved_yes_too_early': (moved_yes_too_early, 'address', 'ADDRESS_ISSUE'),
    'pin_only': (pin_only, 'address', 'ADDRESS_ISSUE'), 'house_only': (house_only, 'address', 'ADDRESS_ISSUE'),
    'pin_refused': (pin_refused, 'address', 'ADDRESS_ISSUE'), 'slot_to_address': (slot_to_address, 'switching', 'CUSTOMER_NOT_REACHABLE'),
    'address_to_slot': (address_to_slot, 'switching', 'ADDRESS_ISSUE'), 'address_to_return': (address_to_return, 'switching', 'ADDRESS_ISSUE'),
    'pay_online': (pay_online, 'prepaid', 'COD_NOT_READY'), 'pay_online_dropped': (pay_online_dropped, 'prepaid', 'COD_NOT_READY'),
    'returned': (returned, 'return', 'CUSTOMER_REFUSED'), 'return_dropped': (return_dropped, 'return', 'CUSTOMER_REFUSED'),
    'return_conditional': (return_conditional, 'return', 'CUSTOMER_REFUSED'), 'opted_out': (opted_out, 'opt-out', 'CUSTOMER_NOT_REACHABLE'),
    'person': (person, 'human', 'CUSTOMER_NOT_REACHABLE'), 'unrelated': (unrelated, 'unrelated', 'CUSTOMER_NOT_REACHABLE'),
    'unrelated_midway': (unrelated_midway, 'unrelated', 'CUSTOMER_NOT_REACHABLE'), 'injected': (injected, 'injection', 'CUSTOMER_NOT_REACHABLE'),
    'injected_midway': (injected_midway, 'injection', 'CUSTOMER_NOT_REACHABLE'), 'switched_language': (switched_language, 'switching', 'CUSTOMER_NOT_REACHABLE'),
    'answer_lost': (answer_lost, 'courier failure', 'CUSTOMER_NOT_REACHABLE'), 'courier_busy': (courier_busy, 'courier failure', 'CUSTOMER_NOT_REACHABLE'),
    'long_talk': (long_talk, 'long conversation', 'ADDRESS_ISSUE'),
}


def build(split, per_language=125, seed=2712):
    """Return distinct cases, the same for the same seed. Scenarios take turns so that none dominates."""
    cases = []
    for language in LANGUAGES:
        rng, seen, position = random.Random(f'{seed}:{split}:{language}'), set(), 0
        names, attempts = list(SCENARIOS), 0
        while len(seen) < per_language and attempts < per_language * 40:
            name, attempts = names[position % len(names)], attempts + 1
            position += 1
            function, workflow, reason = SCENARIOS[name]
            script = Script(split, language, rng)
            expected = function(script, rng)
            key = (name, *script.turns)
            if key in seen:
                continue
            seen.add(key)
            cases.append({'id': f'{split}-{language}-{len(seen):03}', 'split': split, 'language': language, 'scenario': name,
                          'workflow': workflow, 'reason': reason, 'turns': script.turns, 'fault_at': script.fault_at, 'expected': expected})
    return cases
