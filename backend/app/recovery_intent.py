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
    needs_clarification: bool


WORDS = {
    Intent.ADDRESS: ('address', 'pincode', 'landmark', 'पता', 'पिनकोड', 'முகவரி'),
    Intent.PREPAID: ('prepaid', 'payment link', 'pay online', 'online pay', 'ऑनलाइन पेमेंट', 'பணம் செலுத்த'),
    Intent.REFUSAL: ('cancel', 'refuse', 'return to origin', 'नहीं चाहिए', 'ரத்து'),
    Intent.REATTEMPT: ('reschedule', 'deliver tomorrow', 'retry delivery', 'parso', 'bhejna',
                       'कल भेज', 'परसों', 'நாளை', 'மறுநாள்'),
}
SLOTS = {
    'morning': ('morning', 'subah', 'सुबह', 'காலை'),
    'afternoon': ('afternoon', 'dopahar', 'दोपहर', 'மதியம்'),
    'evening': ('evening', 'shaam', 'शाम', 'மாலை'),
}


def _contains(text: str, term: str) -> bool:
    return bool(re.search(r'(?<!\w)' + re.escape(term) + r'(?!\w)', text))


def interpret(text: str) -> Interpretation:
    normalized = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    normalized = re.sub(r'\s+', ' ', normalized).strip(' .!?।')
    language = 'en'
    if re.search(r'[\u0b80-\u0bff]', normalized):
        language = 'ta'
    elif re.search(r'[\u0900-\u097f]', normalized):
        language = 'hi'
    elif re.search(r'\b(kal|parso|bhejna|mat|nahi|chahiye|mein|haan|subah|shaam)\b', normalized):
        language = 'hinglish'
    if normalized in STOP_PHRASES:
        return Interpretation(primary=Intent.OPT_OUT, secondary=[], negated=[],
                              language=language, needs_clarification=False)
    positive, negated = [], []
    for clause in re.split(r'[,;]|\bbut\b', normalized):
        for intent, words in WORDS.items():
            matched = [word for word in words if _contains(clause, word)]
            if not matched:
                continue
            has_negation = bool(re.search(r"\b(nahi|mat|never|don't|do not|no)\b|வேண்டாம்", clause))
            target = negated if has_negation else positive
            if intent not in target:
                target.append(intent)
    active = [intent for intent in positive if intent not in negated]
    slots = [slot for slot, words in SLOTS.items() if any(_contains(normalized, word) for word in words)]
    pincodes = set(re.findall(r'(?<!\d)[1-9][0-9]{5}(?!\d)', normalized)) if Intent.ADDRESS in active else set()
    return Interpretation(primary=active[0] if active else Intent.UNKNOWN, secondary=active[1:],
                          negated=negated, language=language,
                          slot=slots[0] if len(slots) == 1 else None,
                          pincode=next(iter(pincodes)) if len(pincodes) == 1 else None,
                          needs_clarification=len(active) != 1 or bool(negated)
                          or len(slots) > 1 or len(pincodes) > 1)
