"""Local typed interpretation. Interpretation never authorizes shipment writes."""
import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from app.address_dialogue import has_moved
from app.recovery_language import find_date, find_days, find_slots, find_weekdays, has_term, is_contact_stop, simplify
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
    day_offset: Literal[0, 1, 2, 3] | None = None
    weekday: int | None = None
    day_month: tuple[int, int | None] | None = None
    needs_clarification: bool


WORDS = {
    Intent.ADDRESS: ('address', 'addres', 'adress', 'pincode', 'pin code', 'landmark', 'house number', 'house no',
                     'pata', 'पता', 'पते', 'पिनकोड', 'पिन कोड', 'निशानी', 'मकान नंबर',
                     'முகவரி', 'விலாசம்', 'அடையாளம்', 'அஞ்சல் குறியீடு', 'பின்கோடு'),
    Intent.PREPAID: ('prepaid', 'payment link', 'upi', 'pay online', 'online pay', 'online payment', 'pay by card',
                    'gpay', 'g pay', 'google pay', 'phonepe', 'phone pe', 'paytm', 'pay digitally', 'net banking',
                    'online paisa', 'online bhugtan', 'card se payment', 'card se pay',
                    'online kar du', 'online kar doon', 'online kar dun', 'online de du', 'online de doon',
                    'ऑनलाइन पेमेंट', 'ऑनलाइन भुगतान', 'ऑनलाइन पैसे', 'यूपीआई', 'पेमेंट लिंक', 'भुगतान का लिंक', 'प्रीपेड',
                    'பணம் செலுத்த', 'ஆன்லைனில் செலுத்த', 'ஆன்லைன் பேமெண்ட்', 'யுபிஐ', 'ப்ரீபெய்ட்'),
    Intent.REFUSAL: ('cancel', 'refuse', 'return to origin', 'नहीं चाहिए', 'रद्द', 'कैंसिल', 'ரத்து'),
    Intent.REATTEMPT: ('reschedule', 'deliver tomorrow', 'deliver today', 'retry delivery', 'redeliver', 're-deliver',
                       'deliver it again', 'deliver again', 'try again', 'another attempt', 'new slot', 'another slot',
                       'different time', 'parso', 'bhejna', 'dobara', 'phir se bhej', 'कल भेज', 'आ जाइए', 'aa jao',
                       'दोबारा', 'फिर से भेज', 'परसों', 'நாளை', 'மறுநாள்', 'நாளை மறுநாள்', 'மீண்டும்'),
}
PAST = re.compile(r"\b(?:was|were|came|had|missed|didn't|did not|yesterday|went|waited|tha|thi|the hum|aaya|aaye|gaya|aayi)\b"
                  r'|था|थी|थे|आया|आए थे|गया|நேற்று|வந்தீர்கள்|இருந்தேன்|எடுக்கவில்லை')
NEGATED = re.compile(r"\b(?:nahi|nahin|mat|never|don't|dont|do not|no|not|won't|wont|will not|can't|cannot|can not|unavailable)\b"
                     r'|नहीं|मत|வேண்டாம்|முடியாது|இல்லை')
REMOTE_PAST = re.compile(r'\b(?:tha|thi|aaya|aaye|aayi|gaya|hua)\b|था|थी|थे|आया|गया|हुआ')


def _contains(text: str, term: str) -> bool:
    return has_term(text, term)


_THIS = r"(?:it|this|that|the)(?: (?:parcel|order|package|delivery|item|product|shipment|cod))?"
_POLITE = r"(?:(?:sorry|please|ok|okay|actually|hi|hello|no|yes|now|and)[,.! ]+)*"
REFUSAL = re.compile(
    r"\b(?:don't|do not|dont|no longer|never) (?:really )?(?:want|need) " + _THIS
    + r"|\bnot interested\b|\bno longer (?:want|need|interested)"
    r"|\b(?:never|didn't|did not|haven't|have not) (?:place[d]? |order(?:ed)? )(?:this|it|any|the|anything)"
    r"|\b(?:i |permanently |want to |to )*(?:refuse|reject) (?:to (?:accept|take) )?" + _THIS
    + r"|(?:^|[,.;!] ?|\bplease |\bjust |want to |can you )(?:cancel|return) (?:it|(?:this|the|my)(?: (?:parcel|order|package|delivery|shipment))?)\b"
    r"|(?:^|[,.;!] ?|\bplease |\bjust )cancel[.! ]*$|\b(?:send|take) (?:it|this|the (?:parcel|order|package)|(?:this|the) parcel) back\b"
    r"|\breturn (?:this |the |it )?(?:parcel |order )?to (?:origin|sender|the seller|seller)"
    r"|\b(?:nahi|nahin) chahiye\b|\bcancel (?:kar|karo|kr)\w*|\bwapas (?:le ja|bhej|kar)\w*"
    r"|\border (?:hi )?(?:nahi|nahin) kiya\b|\bmana kar (?:do|dijiye|raha|rahi)"
    r'|नहीं चाहिए|(?:रद्द|कैंसिल) कर|वापस (?:ले जा|भेज|कर)|ऑर्डर (?:ही )?नहीं किया'
    r'|(?:பார்சல்|ஆர்டர்|பொருள்|இது|இனி)[^.,!]{0,20}வேண்டாம்|^வேண்டாம்$|ரத்து செய்|கேன்சல்|திருப்பி (?:அனுப்பு|எடுத்து)'
    r'|ஆர்டர் செய்யவில்லை')
# "Not today" and "do not cancel" are not refusals of the parcel.
KEEP = re.compile(r"\b(?:don't|do not|dont|never|not) (?:want to )?cancel|\bcancel (?:mat|nahi|na|nahin)\b|\bwhy .{0,40}cancel"
                  r"|(?:रद्द|कैंसिल) (?:मत|न|नहीं)|ரத்து (?:செய்யாதீர்கள்|செய்ய வேண்டாம்)"
                  r"|\bdiscount|\b(?:message|call|link|otp|discount|refund)s? (?:nahi|nahin) chahiye"
                  r'|\bbut\b|\blekin\b|लेकिन|ஆனால்|\bif\b|\bunless\b|\bagar\b|अगर')


def is_explicit_refusal(text: str) -> bool:
    """A request to give up the parcel for good. It still needs a separate confirmation before any return."""
    value = simplify(text)
    if not REFUSAL.search(value) or KEEP.search(value) or '?' in value:
        return False
    if find_days(value) or find_slots(value) or find_weekdays(value) or find_date(value):
        return False
    return not any(_contains(value, word) for intent in (Intent.ADDRESS, Intent.PREPAID) for word in WORDS[intent])


HINGLISH = re.compile(
    r'\b(?:kal|parso|parson|bhejna|bhej|bhejo|mat|nahi|nahin|chahiye|mein|haan|haanji|subah|shaam|dopahar|raat|aaj|jeeta|'
    r'batao|toh|pehle|pagal|bekaar|hai|hain|karo|kar|kijiye|dijiye|karna|mujhe|mera|meri|mere|kya|theek|thik|wapas|'
    r'bhaiya|baje|pata|galat|sahi|ghar|aap|tum|hoon|raha|rahi|chalega|dobara|bilkul|pakka|ruko|kab|kyun|abhi|karu|karun|karoon|karein|doon)\b')


def interpret(text: str, *, collecting_slot: bool = False) -> Interpretation:
    # The "no" in "house no is missing" means number, not refusal.
    normalized = re.sub(r'\b(house|flat|plot|door|room|shop|building|block|lane|street|gali|phone|contact|h) no\b',
                        r'\1 number', simplify(text)).strip(' .!?।')
    language = 'en'
    if re.search(r'[\u0b80-\u0bff]', normalized):
        language = 'ta'
    elif re.search(r'[\u0900-\u097f]', normalized):
        language = 'hi'
    elif HINGLISH.search(normalized):
        language = 'hinglish'
    if normalized in STOP_PHRASES or is_contact_stop(text):
        return Interpretation(primary=Intent.OPT_OUT, secondary=[], negated=[],
                              language=language, needs_clarification=False)
    if is_explicit_refusal(text):
        return Interpretation(primary=Intent.REFUSAL, secondary=[], negated=[],
                              language=language, needs_clarification=False)
    positive, negated = [], []
    clauses = [part for part in re.split(r'[,;।.!?](?:\s+|$)|\b(?:but|instead|so|please|lekin)\b|लेकिन|ஆனால்', normalized)
               if part and part.strip()]
    for clause in clauses:
        for intent, words in WORDS.items():
            if not any(_contains(clause, word) for word in words):
                continue
            has_negation = bool(re.search(r"\b(nahi|mat|never|don't|do not|no)\b|வேண்டாம்|मत", clause))
            target = negated if has_negation and not (intent == Intent.PREPAID and 'cash' in clause) else positive
            if intent not in target:
                target.append(intent)
    if Intent.ADDRESS not in positive + negated and has_moved(text):
        positive.insert(0, Intent.ADDRESS)  # Someone who moved needs a new address, whatever else they ask for.
    active = [intent for intent in positive if intent not in negated]
    # Times in a clause about the past or a time the customer rules out are not requests.
    usable = [clause for clause in clauses if not NEGATED.search(clause) and not PAST.search(clause)]
    scheduling_text = ' , '.join(usable)
    slots, days = find_slots(scheduling_text), find_days(scheduling_text)
    weekdays, day_month = find_weekdays(scheduling_text), find_date(scheduling_text)
    if not days and not weekdays and not day_month and any(
            (_contains(clause, 'kal') or _contains(clause, 'कल')) and not REMOTE_PAST.search(clause) for clause in usable):
        days = [1]
    if day_month or weekdays:
        # A named date is more specific than a relative word such as "next".
        days = days if len(days) > 1 else []
    timed = len(days) + len(weekdays) + bool(day_month) + len(slots)
    if not active and timed and (not negated or negated == [Intent.REATTEMPT]):
        active.append(Intent.REATTEMPT)
        negated = []
    if Intent.REATTEMPT not in active:
        days, weekdays, day_month = [], [], None
    pincodes = set()
    if Intent.ADDRESS in active:
        pincodes = set(re.findall(r'(?<!\d)[1-9][0-9]{5}(?!\d)', normalized))
    return Interpretation(primary=active[0] if active else Intent.UNKNOWN, secondary=active[1:],
                          negated=negated, language=language,
                          slot=slots[0] if len(slots) == 1 else None,
                          pincode=next(iter(pincodes)) if len(pincodes) == 1 else None,
                          day_offset=days[0] if len(days) == 1 else None,
                          weekday=weekdays[0] if len(weekdays) == 1 and not day_month else None,
                          day_month=day_month,
                          needs_clarification=len(active) != 1 or bool(negated)
                          or len(slots) > 1 or len(pincodes) > 1 or len(days) + len(weekdays) > 1)
