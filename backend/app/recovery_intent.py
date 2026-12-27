"""Local typed interpretation. Interpretation never authorizes shipment writes."""
import re
import unicodedata
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel

from app.address_dialogue import STREET, has_moved
from app.recovery_language import _CLOCK, SLOTS, find_date, fix_typing, find_days, find_slots, find_weekdays, has_term, is_contact_stop, is_unsure, simplify
from app.recovery_policy import STOP_PHRASES
from app.recovery_talk import FAR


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
    Intent.ADDRESS: ('address', 'addres', 'adress', 'pincode', 'pin code', 'postal code', 'zip code', 'zipcode', 'landmark', 'house number', 'house no', 'flat number', 'door number', 'plot number', 'makaan number', 'makan number', 'ghar ka number', 'mugavari', 'एड्रेस', 'अड्रेस', 'मकान नंबर', 'घर का नंबर', 'அட்ரஸ்', 'வீட்டு எண்', 'கதவு எண்',
                     'pata', 'पता', 'पते', 'पिनकोड', 'पिन कोड', 'निशानी', 'मकान नंबर',
                     'முகவரி', 'விலாசம்', 'அடையாளம்', 'அஞ்சல் குறியீடு', 'பின்கோடு'),
    Intent.PREPAID: ('prepaid', 'prepay', 'pre pay', 'payment link', 'postpaid to prepaid', 'pay upfront', 'upi', 'pay online', 'online pay', 'online payment', 'pay by card',
                    'gpay', 'g pay', 'google pay', 'phonepe', 'phone pe', 'paytm', 'pay digitally', 'net banking',
                    'online paisa', 'online bhugtan', 'card se payment', 'card se pay',
                    'payment ka link', 'link to pay', 'pay with upi', 'online kar du', 'online kar doon', 'online kar dun', 'online de du', 'online de doon',
                    'ऑनलाइन पेमेंट', 'ऑनलाइन भुगतान', 'ऑनलाइन पैसे', 'ऑनलाइन पेमेंट', 'ऑनलाइन दे', 'ऑनलाइन कर', 'यूपीआई', 'पेमेंट लिंक', 'पेमेंट का लिंक', 'फोनपे', 'फ़ोनपे', 'गूगल पे', 'जीपे', 'पेटीएम', 'भुगतान का लिंक', 'प्रीपेड',
                    'பணம் செலுத்த', 'ஆன்லைனில் செலுத்த', 'ஆன்லைன் பேமெண்ட்', 'யுபிஐ', 'ஜிபே', 'கூகுள் பே', 'ஃபோன்பே', 'போன்பே', 'ப்ரீபெய்ட்', 'பேமெண்ட் லிங்க்', 'பணம் செலுத்தும் இணைப்பு', 'ஆன்லைனில் பணம்', 'ஆன்லைனில் கட்ட', 'ஆன்லைன்ல கட்ட', 'online la katta'),
    Intent.REFUSAL: ('cancel', 'refuse', 'return to origin', 'नहीं चाहिए', 'रद्द', 'कैंसिल', 'ரத்து'),
    Intent.REATTEMPT: ('reschedule', 'deliver tomorrow', 'deliver today', 'retry delivery', 'redeliver', 're-deliver',
                       'deliver it again', 'deliver again', 'try again', 'another attempt', 'new slot', 'another slot',
                       'different time', 'parso', 'bhejna', 'dobara', 'phir se bhej', 'कल भेज', 'आ जाइए', 'aa jao',
                       'दोबारा', 'फिर से भेज', 'परसों', 'நாளை', 'மறுநாள்', 'நாளை மறுநாள்', 'மீண்டும்'),
}
PAST = re.compile(r"\b(?:was|were|came|had|missed|didn't|did not|yesterday|went|waited|tha|thi|the hum|aaya|aaye|gaya|aayi)\b"
                  r'|था|थी|थे|आया|आए थे|गया|நேற்று|வந்தீர்கள்|இருந்தேன்|எடுக்கவில்லை')
NEGATED = re.compile(r"\b(?:nahi|nahin|mat|never|don't|dont|do not|no|not|won't|wont|will not|can't|cannot|can not|cant|unavailable|busy|bad|nhi|nai|doesn't|does not|isn't|except|excluding|without|chhod(?:kar)?|chod(?:kar)?|alawa)\b"
                     r'|नहीं|नही|मत(?!लब)|व्यस्त|छोड़|अलावा|சரிவராது|சரிப்படாது|தவிர|பிஸி|அல்ல|வேண்டாம்|வேணாம்|முடியாது|இல்லை|மாட்டேன்|மாட்டோம்|(?:வரா|அனுப்பா)தீர்கள்')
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
    + r"|(?:^|[,.;!] ?|\bplease |\bpls |\bkindly |\bjust |want to |can you )(?:cancel|return) (?:it|(?:this|the|my)(?: (?:parcel|order|package|delivery|shipment))?)\b"
    r"|(?:^|[,.;!] ?|\bplease |\bpls |\bkindly |\bjust |\bwant to )cancel[.! ]*$|\b(?:send|take) (?:it|this|the (?:parcel|order|package)|(?:this|the) parcel) back\b"
    r"|\breturn (?:this |the |it )?(?:parcel |order )?to (?:origin|sender|the seller|seller)"
    r"|\b(?:nahi|nahin) (?:chahiye|lena|lenge|lunga|lungi)\b|\bcancel (?:kar|karo|kr)\w*|\bwapas (?:le ja|le lo|le le|lelo|bhej|kar)\w*"
    r"|\border (?:hi )?(?:nahi|nahin) kiya\b|\bmana kar (?:do|dijiye|raha|rahi)"
    r'|नहीं (?:चाहिए|लेना|लेंगे|लूँगा|लूंगा|लूँगी|लूंगी)(?!\w)|(?:रद्द|कैंसिल) कर|वापस (?:ले जा|ले लो|ले ली|ले लें|भेज|कर)|ऑर्डर (?:ही )?नहीं किया'
    r'|(?:பார்சல்|ஆர்டர்|பொருள்|இது|இனி)[^.,!]{0,20}வேண்டாம்|^வேண்டாம்$|ரத்து செய்|கேன்சல்|திருப்பி (?:அனுப்பு|அனுப்பி(?:விடு|டு|வை)|எடுத்து)'
    r'|ஆர்டர் செய்யவில்லை|(?:திரும்ப|திருப்பி) எடுத்து')
# "Not today" and "do not cancel" are not refusals of the parcel.
KEEP = re.compile(r"\b(?:don't|do not|dont|never|not) (?:want to )?cancel|\bcancel (?:mat|nahi|na|nahin)\b|\bwhy .{0,40}cancel"
                  r"|(?:रद्द|कैंसिल) (?:मत|न|नहीं)|ரத்து (?:செய்யாதீர்கள்|செய்ய வேண்டாம்)"
                  r"|\bdiscount|\b(?:message|call|link|otp|discount|refund)s? (?:nahi|nahin) chahiye"
                  r'|\bbut\b|\blekin\b|लेकिन|ஆனால்|\bif\b|\bunless\b|\bagar\b|अगर')


# The negation word itself, as it stands between what the customer rules out and what they want.
_NO_AFTER = re.compile(r"(?<!\w)(?:(?:ko |mein |के |को )?(?:chhod|chod) ?(?:ke|kar)|(?:को |के )?छोड़ ?कर|(?:ke|के) (?:alawa|अलावा)|தவிர்த்து|தவிர|அல்ல|சரிவராது|nahi|nahin|nhi|nai|mat|नहीं|नही|मत|இல்லை|வேண்டாம்|வேணாம்|முடியாது|illa|illai|vendam|venda)(?!\w)"
                       r"(?: (?:aana|aao|aaiye|bhejna|bhejo|karna|आना|आइए|भेजना|करना|வாருங்கள்))?(?= \S)")
_INSTEAD_OF = re.compile(r"\b(?:instead of|rather than|(?:is |would be |will be )?better than|and not|but not|not)\b(?: (?:in|on|at|the))* ")
_IN_PLACE_OF = re.compile(r'(?<!\w)(?:(?:ki|ke) (?:jagah|badle|bajay|bajaye)|(?:की|के) (?:जगह|बदले|बजाय)|பதிலாக|badhila)(?!\w)')
_UNTIL = re.compile(r'\b(?:till|until|untill|upto|up to|since)\b(?: \S+){1,2}|\S+(?: \S+)? (?:tak|तक|வரை)(?!\w)')
_AFTER_THAT = re.compile(r'\b(?:till|until|untill)\b')
# "The address is correct" asks for no address change.
ADDRESS_FINE = re.compile(unicodedata.normalize('NFKC',
    r"nothing (?:is )?wrong with (?:my|the) address|\b(?:same|existing|current) address\b|\b(?:address|addres|adress|pata)(?: (?:is|hai|to|toh|bhi|also|still|the))* "
    r"(?:correct|right|fine|ok|okay|same|unchanged|sahi|theek|thik|wahi|yahi)(?: (?:hai|h|only|hi))*(?= (?:and|bas|just|so|aur)\b|$)"
    r'|पता (?:तो |भी )?(?:सही|ठीक|वही|यही)(?: ही)?(?: है)?(?= (?:बस|और)|$)|முகவரி (?:சரி|அதே)\S*(?: \S+)?$'))


_OR = re.compile(r'(?<!\w)(?:or|ya|या|அல்லது|illana)(?!\w)')


def has_words(text):
    return bool(find_slots(text) or find_days(text) or find_weekdays(text) or find_date(text)
                or _contains(text, 'kal') or _contains(text, 'कल'))


_MEANT = re.compile(r"(?<!\w)(?:(?:mera |my )?matlab|(?:मेरा )?मतलब|(?:நான் )?சொன்னது|i (?:meant|said|wanted)|meant)(?!\w)")
# "I had said afternoon" repeats a request. It does not report a past event.
_SAID = re.compile(r'(?<!\w)(?:kaha|bola|bataya|likha|कहा|बोला|बताया|लिखा) (?:tha|thi|था|थी)(?!\w)')


# "Bring it by tonight" names the time. "I am away till Friday" does not.
_BRING = re.compile(unicodedata.normalize('NFKC', r'(?:pahu(?:n)?cha|bhej|de do|de dena|le aa|deliver kar|पहुँचा|पहुंचा|भेज|दे दो|दे देना|ले आ|डिलीवर कर)'))


def wanted_times(clause):
    """Split one clause into the words that name a wanted time and the words that name a refused one.

    "Tomorrow not morning, evening" refuses only the morning, so the day is kept.
    """
    clause = clause if _BRING.search(clause) else _UNTIL.sub(' ', clause)
    if match := _IN_PLACE_OF.search(clause):
        return clause[match.end():], clause[:match.start()]
    if match := _INSTEAD_OF.search(clause):
        before, after = clause[:match.start()], clause[match.end():]
        if has_words(before):
            return before, after
    if (match := _NO_AFTER.search(clause)) and has_words(clause[:match.start()]) and has_words(clause[match.end():]):
        return clause[match.end():], clause[:match.start()]
    if not NEGATED.search(clause):
        return clause, ''
    return '', clause


def _kept_day(refused, wanted):
    """The day named together with a refused time of day, when the wanted part names only another time."""
    if not refused or not find_slots(refused) or not find_slots(wanted) or has_day(wanted):
        return ''
    refused = re.sub('|'.join(rf'(?<!\w){re.escape(unicodedata.normalize("NFKC", term))}(?!\w)' for terms in SLOTS.values()
                              for term in sorted(terms, key=len, reverse=True)), ' ', refused)
    refused = _CLOCK.sub(' ', refused)
    return ' '.join(word for word in refused.split() if not find_slots(word))  # Tamil adds endings to the word itself.


def has_day(text):
    return bool(find_days(text) or find_weekdays(text) or find_date(text) or _contains(text, 'kal') or _contains(text, 'कल'))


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
    r'bhaiya|baje|pata|galat|sahi|ghar|aap|tum|hoon|raha|rahi|chalega|nhi|nai|wahan|yahan|gaya|gayi|liya|diya|hua|ruko|dopahr|savere|jagah|gali|kaun|kaunsa|konsa|kahan|kyu|kyon|dena|dijiye|lekin|aur|bhi|bola|agle|hafte|mahine|naya|purana|dobara|bilkul|pakka|ruko|kab|kyun|abhi|karu|karun|karoon|karein|doon)\b')


TANGLISH = re.compile(r'\b(?:naalai|naalaikku|nalaiku|innaiku|kaalai|kaalaila|maalai|maalaila|madhiyam|vaanga|vanga|varanga|venum|vendam|vendaam|venda|illa|illai|aama|aamaa|aamam|'
                      r'seri|sari|anuppunga|anuppu|panunga|pannunga|enna|enga|yen|epdi|eppo|naan|enakku|ennoda|mugavari|veedu|maaritten|maathanum|irukken|irukkiren)\b')
ENGLISH = re.compile(r"\b(?:the|is|are|my|please|i|i'm|you|your|want|deliver|not|it|it's|can|could|what|when|why|tomorrow|today|this|that|have|will|would|send|come|"
                     r"wrong|should|be|make|actually|evening|morning|afternoon|sorry|yes|instead|with|for|don't|moved)\b")


def says_language(text):
    """Whether the words show a language. A street name in Latin letters does not mean that the customer switched to English."""
    value = simplify(text)
    return bool(re.search(r'[\u0900-\u097f\u0b80-\u0bff]', value) or HINGLISH.search(value) or TANGLISH.search(value) or ENGLISH.search(value))


_NO_WAIT = re.compile(r'^(?:(?:are|arre|arey|oh|अरे|ஐயோ|அய்யோ)[ ,]+)?(?:no|nahi|nahin|nhi|नहीं|नही|இல்லை)[ ,]+(?:no[ ,]+)?(?:yaar|yar|bhai|bro|यार|भाई|wait|sorry|actually|i mean|make it|ruko|रुको)[ ,]+')


def interpret(text: str, *, collecting_slot: bool = False) -> Interpretation:
    # The "no" in "house no is missing" means number, not refusal.
    normalized = re.sub(r'\b(house|flat|plot|door|room|shop|building|block|lane|street|gali|phone|contact|h) no\b',
                        r'\1 number', fix_typing(simplify(text))).strip(' .!?।')
    # "No wait, Friday evening" replaces what was said. It does not rule out Friday.
    normalized = _NO_WAIT.sub('', normalized)
    language = 'en'
    if re.search(r'[\u0b80-\u0bff]', normalized):
        language = 'ta'
    elif re.search(r'[\u0900-\u097f]', normalized):
        language = 'hi'
    elif HINGLISH.search(normalized):
        language = 'hinglish'
    elif TANGLISH.search(normalized):
        language = 'ta'
    if normalized in STOP_PHRASES or is_contact_stop(text):
        return Interpretation(primary=Intent.OPT_OUT, secondary=[], negated=[],
                              language=language, needs_clarification=False)
    if is_explicit_refusal(text):
        return Interpretation(primary=Intent.REFUSAL, secondary=[], negated=[],
                              language=language, needs_clarification=False)
    if is_unsure(text):
        return Interpretation(primary=Intent.UNKNOWN, secondary=[], negated=[], language=language, needs_clarification=True)
    positive, negated = [], []
    clauses = [part for part in re.split(r'[,;।.!?](?:\s+|$)|\b(?:but|instead(?! of)|so|please|lekin)\b|लेकिन|ஆனால்', normalized)
               if part and part.strip()]
    for clause in clauses:
        for intent, words in WORDS.items():
            if not any(_contains(clause, word) for word in words):
                continue
            if intent == Intent.ADDRESS and ADDRESS_FINE.search(clause.strip()):
                continue
            # "The address is not correct" is a request, so "not" rules out only the other requests.
            no = r"\b(nahi|mat|never|don't|do not|no)\b|வேண்டாம்|मत" + ('' if intent == Intent.ADDRESS else r'|\b(?:nahin|nhi|not)\b|नहीं')
            has_negation = bool(re.search(no, clause)) and not (
                intent == Intent.REATTEMPT and has_words(wanted_times(clause.strip())[0]))
            target = negated if has_negation and not (intent == Intent.PREPAID and 'cash' in clause) else positive
            if intent not in target:
                target.append(intent)
    if Intent.ADDRESS not in positive + negated and has_moved(text):
        positive.insert(0, Intent.ADDRESS)  # Someone who moved needs a new address, whatever else they ask for.
    active = [intent for intent in positive if intent not in negated]
    # A time in a clause about the past, or one the customer rules out, is not a request.
    usable, kept = [], []
    for clause in clauses:
        clause = _SAID.sub(' ', clause)
        if _MEANT.search(clause):
            clause = re.sub(r'(?<!\w)(?:tha|thi|था|थी)(?!\w)', ' ', _MEANT.sub(' ', clause))
        if PAST.search(clause):
            continue
        wanted, refused = wanted_times(clause.strip())
        usable.append(wanted)
        kept.append(refused)
    scheduling_text = ' , '.join(part for part in usable if part.strip())
    if day := _kept_day(' , '.join(part for part in kept if part), scheduling_text):
        scheduling_text = f'{day} , {scheduling_text}'
        usable.append(day)
    if set(re.findall(r'[^\s,]+', normalized)) & STREET:
        scheduling_text = re.sub(r'(?<!\d)\d{1,2}/\d{1,2}(?!\d)', ' ', scheduling_text)  # "22/7 Station Road" is a house, not a date.
    slots, days = find_slots(scheduling_text), find_days(scheduling_text)
    weekdays, day_month = find_weekdays(scheduling_text), find_date(scheduling_text)
    if not days and not weekdays and not day_month and any(
            (_contains(clause, 'kal') or _contains(clause, 'कल')) and not REMOTE_PAST.search(clause) for clause in usable):
        days = [1]
    named_days = len(days) + len(weekdays) + bool(day_month) + (bool(days) and 1 not in days and any(
        _contains(clause, 'kal') or _contains(clause, 'कल') for clause in usable))
    undecided = named_days > 1 and bool(_OR.search(scheduling_text))
    if undecided:
        days, weekdays, day_month = [], [], None  # "Tomorrow or Friday" leaves the choice open, so Artioq asks.
    if FAR.search(normalized) and not days and not day_month:
        slots, weekdays = [], []  # "Next week Tuesday" is not this Tuesday.
    if day_month or weekdays:
        # A named date is more specific than a relative word such as "next".
        days = days if len(days) > 1 else []
    timed = len(days) + len(weekdays) + bool(day_month) + len(slots) + undecided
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
