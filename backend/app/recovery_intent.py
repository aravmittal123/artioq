"""Local typed interpretation. Interpretation never authorizes shipment writes."""
import re
import unicodedata
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from app.recovery_policy import STOP_PHRASES


class Intent(StrEnum):
    REATTEMPT = 'reattempt'
    ADDRESS = 'address_update'
    PREPAID = 'prepaid'
    REFUSAL = 'rto'
    OPT_OUT = 'opt_out'
    UNKNOWN = 'unknown'


class Interpretation(BaseModel):
    primary: Intent
    secondary: list[Intent]
    negated: list[Intent]
    language: Literal['en', 'hi', 'hinglish', 'ta']
    slot: Literal['morning', 'afternoon', 'evening'] | None = None
    pincode: str | None = None
    day_offset: Literal[0, 1, 2] | None = None
    needs_clarification: bool


WORDS = {
    Intent.ADDRESS: ('address', 'pincode', 'landmark', 'pata', 'पता', 'पिनकोड', 'पिन कोड', 'निशानी',
                     'முகவரி', 'அடையாளம்', 'அஞ்சல் குறியீடு'),
    Intent.PREPAID: ('prepaid', 'payment link', 'upi link', 'pay online', 'online pay',
                    'ऑनलाइन पेमेंट', 'ऑनलाइन भुगतान', 'பணம் செலுத்த', 'ஆன்லைனில் செலுத்தலாமா'),
    Intent.REFUSAL: ('cancel', 'refuse', 'return to origin', 'नहीं चाहिए', 'ரத்து'),
    Intent.REATTEMPT: ('reschedule', 'deliver tomorrow', 'deliver today', 'retry delivery', 'parso', 'bhejna',
                       'कल भेज', 'आ जाइए', 'aa jao', 'परसों', 'நாளை', 'மறுநாள்', 'நாளை மறுநாள்'),
}
SLOTS = {
    'morning': ('morning', 'subah', 'सुबह', 'காலை'),
    'afternoon': ('afternoon', 'dopahar', 'दोपहर', 'மதியம்'),
    'evening': ('evening', 'shaam', 'शाम', 'மாலை'),
}
RELATIVE_DAYS = {
    0: ('today', 'aaj', 'आज', 'இன்று'),
    1: ('tomorrow', 'நாளை'),
    2: ('day after tomorrow', 'parso', 'परसों', 'மறுநாள்'),
}


def _contains(text: str, term: str) -> bool:
    return bool(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text))


REFUSAL = re.compile(r'(?:i (?:permanently refuse|refuse) (?:this|the) (?:parcel|delivery)|'
                     r'return (?:this|the) parcel to origin|mujhe (?:ye|yeh) parcel nahi chahiye|'
                     r'मुझे (?:यह|ये) (?:पार्सल|ऑर्डर) नहीं चाहिए|'
                     r'(?:इस|यह) (?:पार्सल|ऑर्डर) वापस भेज (?:दो|दीजिए)|'
                     r'இந்த (?:பார்சல்|ஆர்டர்) (?:எனக்கு )?வேண்டாம்|'
                     r'இந்த பார்சலை திருப்பி அனுப்புங்கள்)[.!। ]*', re.I)

RETURN_REQUEST = re.compile(
    r'(?:(?:i (?:never ordered this|do not want (?:this|the) (?:order|parcel)))[.!]\s*(?:cancel it|send it back)|'
    r'maine (?:yeh? )?order (?:hi )?nahi kiya[.!]\s*cancel karo|'
    r'अब नहीं चाहिए\s*[,।]\s*वापस ले जाइए|'
    r'मैंने यह ऑर्डर नहीं किया[।.]\s*रद्द कीजिए|'
    r'நான் இதை ஆர்டர் செய்யவில்லை[.!]\s*ரத்து செய்யுங்கள்|'
    r'(?:please\s+)?send (?:the|this) parcel back|'
    r'i (?:don[’\x27]t|do not) want (?:it|this parcel) anymore,\s*(?:please )?(?:return it|send it back)|'
    r'nahi chahiye ab,\s*wapas le jao|'
    r'இனி வேண்டாம்,\s*திருப்பி அனுப்புங்கள்)[.!। ]*', re.I,
)


def is_explicit_refusal(text: str) -> bool:
    normalized = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    normalized = re.sub(r'\s+', ' ', normalized).strip()
    return bool(REFUSAL.fullmatch(normalized) or RETURN_REQUEST.fullmatch(normalized))


def interpret(text: str, *, collecting_slot: bool = False) -> Interpretation:
    normalized = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    normalized = re.sub(r'\s+', ' ', normalized).strip(' .!?।')
    language = 'en'
    if re.search(r'[\u0b80-\u0bff]', normalized):
        language = 'ta'
    elif re.search(r'[\u0900-\u097f]', normalized):
        language = 'hi'
    elif re.search(r'\b(kal|parso|bhejna|mat|nahi|chahiye|mein|haan|subah|shaam|aaj|jeeta|batao|toh|pehle|pagal|bekaar)\b', normalized):
        language = 'hinglish'
    if normalized in STOP_PHRASES:
        return Interpretation(primary=Intent.OPT_OUT, secondary=[], negated=[],
                              language=language, needs_clarification=False)
    if is_explicit_refusal(normalized):
        return Interpretation(primary=Intent.REFUSAL, secondary=[], negated=[],
                              language=language, needs_clarification=False)
    positive, negated = [], []
    clauses = re.split(r'[,;।.!?](?:\s+|$)|\bbut\b', normalized)
    for clause in clauses:
        for intent, words in WORDS.items():
            matched = [word for word in words if _contains(clause, word)]
            if not matched:
                continue
            has_negation = bool(re.search(r"\b(nahi|mat|never|don't|do not|no)\b|வேண்டாம்", clause))
            target = negated if has_negation else positive
            if intent not in target:
                target.append(intent)
    active = [intent for intent in positive if intent not in negated]
    if not active and not negated and collecting_slot:
        dates = {term for variants in RELATIVE_DAYS.values() for term in variants}
        times = {term for variants in SLOTS.values() for term in variants}
        if normalized in dates | times or any(normalized in {f'{day} {slot}', f'{slot} {day}'}
                                                for day in dates for slot in times):
            active.append(Intent.REATTEMPT)
    scheduling_text = ' '.join(clause for clause in clauses
                               if not re.search(r"\b(nahi|mat|never|don't|do not|no|not)\b|नहीं|வேண்டாம்", clause))
    slots = [slot for slot, words in SLOTS.items() if any(_contains(scheduling_text, word) for word in words)]
    day_text = scheduling_text.replace('day after tomorrow', 'day-after').replace('நாளை மறுநாள்', 'மறுநாள்')
    days = [day for day, words in RELATIVE_DAYS.items() if any(
        _contains(day_text, 'day-after' if word == 'day after tomorrow' else word) for word in words
    )]
    future_delivery_cues = ('आ जाइए', 'aa jao', 'कल भेज', 'भेज दीजिए', 'भेज दो', 'bhej do',
                            'theek hai', 'ठीक है')
    if (not days and len(slots) == 1 and (not active or active == [Intent.REATTEMPT])
            and any(_contains(day_text, term) for term in ('कल', 'kal'))
            and any(_contains(day_text, term) for term in future_delivery_cues)):
        days = [1]
    if not active and not negated and len(days) == len(slots) == 1:
        active.append(Intent.REATTEMPT)
    if Intent.REATTEMPT not in active:
        days = []
    pincodes = set()
    if Intent.ADDRESS in active:
        digit_text = ''.join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in normalized)
        pincodes = set(re.findall(r'(?<!\d)[1-9][0-9]{5}(?!\d)', digit_text))
    return Interpretation(primary=active[0] if active else Intent.UNKNOWN, secondary=active[1:],
                          negated=negated, language=language,
                          slot=slots[0] if len(slots) == 1 else None,
                          pincode=next(iter(pincodes)) if len(pincodes) == 1 else None,
                          day_offset=days[0] if len(days) == 1 else None,
                          needs_clarification=len(active) != 1 or bool(negated)
                          or len(slots) > 1 or len(pincodes) > 1 or len(days) > 1)
