"""Closed-vocabulary recognition of agreement, refusal, opt-out and delivery times.

Agreement is accepted only when every word of the reply is known to be harmless, so a reply
that adds a condition, a change or an unknown word never confirms a proposal.
"""
import re
import unicodedata
from calendar import monthrange
from datetime import date, timedelta

MAX_WORDS = 14


def simplify(text: str) -> str:
    value = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    value = ''.join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in value)
    return re.sub(r'\s+', ' ', value).strip()


def words_of(text: str) -> str:
    """Drop punctuation while keeping Indic vowel signs, which Python does not treat as word characters."""
    return ' '.join(re.sub(r"[.,!;:।…\"“”()\-]+", ' ', simplify(text)).split())


def _vocabulary(*groups):
    # Customer text is normalised, which splits letters such as ज़ in two, so the vocabulary must be normalised as well.
    terms = sorted({unicodedata.normalize('NFKC', term) for group in groups for term in group}, key=len, reverse=True)
    return re.compile('(?:(?:' + '|'.join(map(re.escape, terms)) + r')(?: |$))+')


# A reply made only of these words still needs one STRONG word to count as agreement.
FILLER = (
    'please', 'pls', 'plz', 'thanks', 'thank you', 'thank you so much', 'thankyou', 'that', 'it', 'is', 'this', 'the',
    'slot', 'time', 'for me', 'to me', 'very', 'all', 'now', 'then', 'i', 'am', 'so', 'much', 'sir', 'madam', 'with',
    'ok', 'okay', 'okey', 'k', 'fine', 'good', 'great', 'cool', 'hmm', 'the slot', 'the time', 'the date', 'delivery',
    'ji', 'bhai', 'bhaiya', 'aap', 'hai', 'hain', 'to', 'toh', 'shukriya', 'dhanyavaad', 'dhanyawad', 'mujhe', 'main',
    'जी', 'भाई', 'भैया', 'है', 'हैं', 'तो', 'धन्यवाद', 'शुक्रिया', 'कृपया', 'यह', 'ये', 'मुझे', 'मैं', 'ओके',
    'நன்றி', 'இது', 'அது', 'எனக்கு', 'தயவுசெய்து', 'ஓகே', 'nandri',
)
STRONG = (
    'ji', 'जी', 'theek', 'ठीक',
    'yes', 'y', 'yeah', 'yep', 'yup', 'yess', 'ya', 'confirm', 'confirmed', 'i confirm', 'confirming', 'correct', 'right',
    "that's right", "that's correct", "that's fine", "that's perfect", "it's correct", "it's fine", 'absolutely',
    'definitely', 'sure', 'of course', 'perfect', 'agreed', 'i agree', 'go ahead', 'please do', 'do it', 'book it',
    'schedule it', 'works', 'that works', 'works for me', 'sounds good', 'looks good', 'looks correct', 'looks right',
    'approved', 'proceed', 'done',
    'haan', 'haa', 'ha', 'han', 'haanji', 'haan ji', 'ji haan', 'sahi', 'sahi hai', 'theek hai', 'thik hai', 'theek h',
    'thik h', 'bilkul', 'pakka', 'confirm karo', 'confirm kar do', 'confirm kar dijiye', 'confirm karta hoon',
    'confirm karti hoon', 'confirm hai', 'kar do', 'kar dijiye', 'kar dein', 'chalega', 'manzoor hai', 'manzoor', 'i am sure',
    'हाँ', 'हां', 'जी हाँ', 'जी हां', 'हाँ जी', 'हां जी', 'सही', 'सही है', 'ठीक है', 'बिल्कुल', 'बिलकुल', 'पक्का',
    'कन्फर्म', 'कन्फर्म है', 'कन्फर्म करो', 'कन्फर्म कर दो', 'कन्फर्म करता हूँ', 'कन्फर्म करता हूं', 'कन्फर्म करती हूँ', 'कन्फर्म करती हूं', 'कन्फर्म कर दीजिए', 'मंज़ूर', 'मंजूर', 'कर दो', 'कर दीजिए', 'कर दीजिये', 'पुष्टि करता हूँ',
    'पुष्टि करती हूँ', 'पुष्टि करता हूं', 'पुष्टि करती हूं', 'पुष्टि है', 'मंज़ूर है', 'मंजूर है',
    'ஆம்', 'ஆமா', 'ஆமாம்', 'சரி', 'சரிதான்', 'சரியாக உள்ளது', 'சரியாக இருக்கிறது', 'உறுதி', 'உறுதி செய்கிறேன்',
    'உறுதிப்படுத்துகிறேன்', 'உறுதி செய்யுங்கள்', 'செய்யுங்கள்', 'பண்ணுங்க', 'பண்ணுங்கள்', 'ஒப்புக்கொள்கிறேன்', 'கன்ஃபார்ம்', 'நிச்சயமாக', 'aam', 'aama', 'aamam', 'aamaa', 'seri',
)
# Returning a parcel is final, so a casual "theek hai" is not enough.
CASUAL = frozenset((
    'ji', 'जी', 'theek', 'ठीक',
    'theek hai', 'thik hai', 'theek h', 'thik h', 'chalega', 'ठीक है', 'சரி', 'seri', 'done', 'right', 'works', 'செய்யுங்கள்', 'பண்ணுங்க', 'பண்ணுங்கள்',
    'sure', 'perfect', 'sahi', 'सही', 'ya',
))
EXTRA = {
    'reattempt': ('send it', 'deliver it', 'please deliver', 'bhej do', 'bhej dijiye', 'bhej dena', 'aa jao', 'aa jaiye',
                  'theek rahega', 'theek rahegi', 'भेज दो', 'भेज दीजिए', 'भेज दीजिये', 'आ जाइए', 'ठीक रहेगा', 'ठीक रहेगी',
                  'அனுப்புங்கள்', 'வாருங்கள்', 'வரலாம்', 'செய்யலாம்'),
    'address': ('address', 'the address', 'my address', 'update it', 'update the address', 'change it',
                'change the address', 'pata', 'पता', 'முகவரி', 'yahi', 'यही', 'address update kar do',
                'pata badal do', 'पता बदल दो', 'பதிவு செய்யுங்கள்', 'மாற்றுங்கள்'),
    'payment-mode': ('send', 'send it', 'send me', 'the link', 'link', 'payment link', 'the payment link', 'upi link',
                     'i will pay', "i'll pay", 'bhej do', 'bhejo', 'bhej dijiye', 'link bhej do', 'link bhejo',
                     'लिंक', 'भेजो', 'भेज दो', 'भेज दीजिए', 'भेजिए', 'லிங்க்', 'இணைப்பு', 'அனுப்புங்கள்'),
    'rto': ('return', 'return it', 'send it back', 'cancel it', 'cancel', 'i refuse', 'i refuse it',
            'i refuse this parcel', 'permanently', "i don't want it", 'i do not want it', 'wapas bhej do',
            'wapas le jao', 'wapas kar do', 'cancel kar do', 'cancel karo', 'nahi chahiye', 'वापस भेज दो',
            'वापस भेज दीजिए', 'वापस ले जाइए', 'रद्द कर दो', 'रद्द कीजिए', 'नहीं चाहिए', 'வேண்டாம்',
            'திருப்பி அனுப்புங்கள்', 'ரத்து செய்யுங்கள்'),
}
_ACCEPT = {action: _vocabulary(FILLER, STRONG, EXTRA.get(action, ())) for action in (None, *EXTRA)}


def _contains_term(value, terms):
    return any(f' {unicodedata.normalize("NFKC", term)} ' in f' {value} ' for term in terms)


def is_agreement(text: str, action: str | None = None) -> bool:
    if '?' in text:
        return False
    value = words_of(text)
    if not value or len(value.split()) > MAX_WORDS or not _ACCEPT[action].fullmatch(value):
        return False
    return _contains_term(value, [term for term in STRONG if action != 'rto' or term not in CASUAL])


REJECT = (
    'no', 'nope', 'nah', 'not', 'no no', "don't confirm", 'do not confirm', 'wrong', 'incorrect', 'not correct',
    'not right', 'not this', 'not that', "that's wrong", "that's not right", "it's wrong", 'not ok', 'not okay',
    'cannot', "can't", "that doesn't work", "doesn't work", 'not possible', 'not convenient',
    'nahi', 'nahin', 'nai', 'galat', 'galat hai', 'mat karo', 'mat karna', 'nahi chalega', 'nahi karna', 'bilkul nahi', 'absolutely not', 'no way', 'no thanks', 'nahi aisa nahi', 'aisa nahi',
    'नहीं', 'ना', 'बिल्कुल नहीं', 'बिलकुल नहीं', 'कतई नहीं', 'ऐसा नहीं', 'गलत', 'ग़लत', 'मत करो', 'मत कीजिए', 'இல்லை', 'வேண்டாம்', 'வேணாம்', 'கண்டிப்பாக இல்லை', 'நிச்சயமாக இல்லை', 'நிச்சயமாக வேண்டாம்', 'அப்படி வேண்டாம்', 'தவறு', 'illa', 'illai', 'vendam',
)
_REJECTION = _vocabulary(FILLER, REJECT, ('address', 'पता', 'முகவரி', 'day', 'date'))


# "Pata" means both "address" and "known", so "pata nahi" alone is "I don't know".
_DONT_KNOW = re.compile(r'(?:(?:mujhe|mujhko|hume|humein|to|abhi|मुझे|मुझको|हमें|तो|अभी) )*'
                        r'(?:(?:pata|पता) (?:nahi|nahin|nhi|नहीं)|(?:nahi|nahin|nhi|नहीं) (?:pata|पता))'
                        r'(?: (?:hai|yaar|bhai|है|यार|भाई|जी|ji))*')


def is_unsure(text: str) -> bool:
    return bool(_DONT_KNOW.fullmatch(unicodedata.normalize('NFC', words_of(text))) or _DONT_KNOW.fullmatch(words_of(text)))


def is_rejection(text: str) -> bool:
    """A bare no to the current offer. Anything carrying new details is handled as a correction."""
    value = words_of(text.replace('?', ' '))
    return bool(value and len(value.split()) <= MAX_WORDS and not is_unsure(text) and _REJECTION.fullmatch(value)
                and _contains_term(value, REJECT))


# Contact opt-out

_STOP_CLAUSE = _vocabulary(('stop', 'unsubscribe', 'opt out', 'optout', 'स्टॉप', 'ஸ்டாப்', 'நிறுத்து', 'நிறுத்துங்கள்'),
                           ('please', 'pls', 'just', 'now', 'it', 'me', 'ji', 'i', 'said', 'ok', 'okay', 'thanks',
                            'yes', 'no', 'haan', 'nahi', 'bas', 'हाँ', 'हां', 'नहीं', 'बस', 'ஆம்', 'இல்லை', 'कृपया', 'தயவுசெய்து'))
_STOP_WORD = re.compile(r'(?<![\w])(?:stop|unsubscribe|opt ?out|स्टॉप|ஸ்டாப்|நிறுத்து)')
_MESSAGE_STOP = re.compile(
    r"\b(?:stop|quit)\b (?:(?!and\b)\w+ ){0,2}?(?:messag|messg|text|contact|spam|sms|send(?:ing)? (?:me )?(?:(?:these|this|any|so many|such|more) )?(?:\w+ )?(?:message|text|sms))"
    r"|(?:^|[,.;!]\s*|\b(?:please|pls|plz|just|and|so|also) )(?:don't|do not|dont) (?:ever |send )?(?:message|text|contact|sms|messages|texts)\b"
    r"|\b(?:don't|do not|dont) (?:message|text|contact|msg|sms) me\b|\bnever (?:message|text|contact) me\b|\bno more (?:messages|texts|sms|calls)\b"
    r"|\b(?:remove|delete) (?:me|my (?:phone )?number) from\b|\bopt(?:ing)? (?:me )?out\b|\bunsubscribe\b"
    r"|\b(?:message|messages|msg|msgs|sms)\s+(?:\w+\s+){0,2}?(?:mat|band)\s*(?:kar|bhej|do)\w*"
    r"|\b(?:contact|sampark) (?:mat|na) kar\w*|\b(?:messages?|sms) nahi chahiye"
    r"|(?:मैसेज|मेसेज|मेसेज|संदेश|सन्देश|एसएमएस)\S*\s+(?:\S+\s+){0,2}?(?:(?:मत|बंद|न)\s*(?:कर|भेज)|नहीं चाहिए)"
    r"|\b(?:ab|aage|aur) (?:(?:koi|aur|se) )*(?:messages?|msgs?|sms|calls?) (?:nahi|nahin|nhi|mat)\b(?! (?:aaya|aayi|mila|mili|tha|thi))"
    r"|(?:अब|आगे|और) (?:(?:कोई|और|से) )*(?:मैसेज|मेसेज|मेसेज|संदेश|एसएमएस|कॉल) (?:नहीं|मत)(?! (?:आया|आई|मिला|मिली|था|थी))"
    r"|संपर्क (?:मत|न) कर"
    r"|(?:மெசேஜ்|மெசேஜ்கள்|செய்தி|செய்திகள்|எஸ்எம்எஸ்)\S*\s+(?:\S+\s+){0,2}?(?:வேண்டாம்|வேணாம்|அனுப்பாத|பண்ணாத|செய்யாத|போடாத|நிறுத்து)"
    r"|\b(?:message|msg|sms)\w* (?:\w+ ){0,1}?(?:panna|anuppa|seyya)(?:dh?eenga|dh?e|theenga|adheenga|vendam|venam)\b"
    r"|தொடர்பு ?கொள்ள(?: ?வேண்டாம்|ாதீர்கள்)")
_CALL_STOP = re.compile(
    r"\b(?:stop|quit)\b (?:\w+ ){0,1}?(?:calling|bothering|disturbing)"
    r"|(?:^|[,.;!]\s*|\bplease )(?:don't|do not|dont) (?:ever )?(?:call|disturb|bother) me\b"
    r"|\b(?:call|phone) (?:mat|na) (?:kar|kijiye)\w*|(?:कॉल|फ़ोन|फोन) (?:मत|न) (?:कर|कीजिए)"
    r"|(?:கால்|போன்) (?:செய்ய|பண்ண) ?(?:வேண்டாம்|ாதீர்கள்)")


def is_contact_stop(text: str) -> bool:
    """Recognise a request to stop contact. Asking to stop a delivery is not one."""
    value = simplify(text)
    if any(_STOP_CLAUSE.fullmatch(clause) and _STOP_WORD.search(clause) for clause in
           (words_of(part) for part in re.split(r'[.,!?;।\n]+', value)) if clause and len(clause.split()) <= 6):
        return True
    if re.search(r'(?<!\w)STOP(?!\w)(?!\s+(?i:THE|THIS|MY|DELIVERY|PARCEL|ORDER|SHIPMENT)\b)', text):
        return True
    # "Don't call me before five, deliver tomorrow" is a delivery instruction, not an opt-out.
    return bool(_MESSAGE_STOP.search(value)
                or (_CALL_STOP.search(value) and len(value.split()) <= 10 and not has_time_reference(value)))


# Delivery times

SLOTS = {
    'morning': ('morning', 'first thing', 'mornings', 'mrng', 'subah', 'subha', 'savere', 'sawere', 'subeh', 'subha', 'forenoon', 'सुबह', 'सवेरे', 'सुबेरे', 'காலை', 'kaalai'),
    'afternoon': ('afternoon', 'after noon', 'noon', 'lunch time', 'after lunch', 'post lunch', 'lunch ke baad', 'लंच के बाद', 'dopahar', 'dophar', 'dopeher', 'दोपहर', 'மதிய',
                  'midday', 'mid day', 'dupahar', 'dopahr', 'अपराह्न', 'பிற்பகல', 'நண்பகல', 'மத்தியான', 'madhiyam', 'mathiyam', 'mathiyanam'),
    'evening': ('evening', 'evenings', 'evng', 'night', 'tonight', 'shaam', 'sham', 'raat', 'शाम', 'रात', 'रात्रि', 'संध्या', 'सायंकाल', 'साँझ', 'after work', 'nite', 'sandhya',
                'மாலை', 'இரவ', 'சாயங்கால', 'சாயந்தர', 'ராத்திரி', 'maalai', 'iravu', 'saayangaalam', 'rathiri'),
}
_SEVERAL = {1: r'(?:1|one|a|ek|एक|ஒரு)', 2: r'(?:2|two|do|दो|இரண்டு)', 3: r'(?:3|three|teen|तीन|மூன்று)'}
DAYS = {
    0: ('today', 'tonight', 'aaj', 'आज', 'இன்று', 'இன்றைக்கு', 'இன்னிக்கு', 'இன்னைக்கு', 'innaiku', 'innikku'),
    1: ('tomorrow', 'tommorow', 'tomorow', 'tommorrow', 'tomorrw', 'tmrw', 'tmrow', 'tmr', '2moro', '2morrow', 'நாளை', 'நாளைக்கு', 'naalai', 'naalaikku'),
    2: ('day after tomorrow', 'day after', 'overmorrow', 'parso', 'parson', 'परसों', 'மறுநாள', 'நாளை மறுநாள', 'நாளன்னிக்கு', 'naalai marunaal'),
    3: ('tarso', 'narso', 'तरसों'),
}
WEEKDAYS = (
    ('monday', 'somvar', 'somwar', 'सोमवार', 'திங்கள்', 'திங்கட்கிழமை'),
    ('tuesday', 'mangalvar', 'mangalwar', 'मंगलवार', 'मंगल', 'செவ்வாய்'),
    ('wednesday', 'budhvar', 'budhwar', 'बुधवार', 'புதன'),
    ('thursday', 'guruvar', 'guruwar', 'brihaspativar', 'veervar', 'गुरुवार', 'बृहस्पतिवार', 'वीरवार', 'गुरूवार', 'வியாழ'),
    ('friday', 'shukravar', 'shukrawar', 'शुक्रवार', 'வெள்ளி'),
    ('saturday', 'shanivar', 'shaniwar', 'शनिवार', 'சனி'),
    ('sunday', 'ravivar', 'raviwar', 'itwar', 'रविवार', 'इतवार', 'ஞாயிறு', 'ஞாயிற்றுக்கிழமை'),
)
MONTHS = ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
_MONTH = (r'(?P<month>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:uary|ruary|ch|il|e|y|ust|t|tember|ober|ember)?')
_DATES = (
    re.compile(r'(?<![\w/])(?P<day>\d{1,2})(?:st|nd|rd|th)?(?: of)? ' + _MONTH + r'\b'),
    re.compile(r'\b' + _MONTH + r' (?P<day>\d{1,2})(?:st|nd|rd|th)?\b'),
    re.compile(r'\b(?P<year>20\d\d)-(?P<number>\d{1,2})-(?P<day>\d{1,2})\b'),
    re.compile(r'(?<![\d/])(?P<day>\d{1,2})[/](?P<number>\d{1,2})(?:/20\d\d)?(?![\d/])'),
    re.compile(r'\b(?:on |the )(?P<day>\d{1,2})(?:st|nd|rd|th)\b(?! (?:floor|cross|main|street|block|lane|road|phase|stage))'),
    re.compile(r'(?<!\d)(?P<day>\d{1,2}) (?:tarikh|tareekh|तारीख|ஆம் தேதி|தேதி)'),
)
_CLOCK = re.compile(
    r'(?:(?P<edge>after|before|by|around|at|till|until|from|post)\s+)?(?<!\d)(?P<hour>1[0-2]|0?[1-9])(?::[0-5]\d)?\s*'
    r"(?:(?P<half>am|pm|a\.m\.?|p\.m\.?)(?!\w)|(?P<unit>o'?clock|baje|bje|बजे|மணி))")
_EDGE_CLOCK = re.compile(r'\b(?P<edge>after|before|by|around)\s+(?P<hour>1[0-2]|0?[1-9])(?::[0-5]\d)?(?![\d\w/])'
                         r'(?! (?:days?|weeks?|hours?|din|january|jan|dec))')


_BETWEEN = re.compile(r'(?:between |from )?(?<!\d)(?P<first>1[0-2]|0?[1-9])(?: ?(?:am|pm|baje|बजे))? ?(?:and|to|se|से|-|–) ?(?P<last>1[0-2]|0?[1-9])(?!\d)'
                      r'(?= ?(?:am|pm|baje|bje|बजे|மணி|o\'?clock)|(?<=and \d)|(?<=and \d\d)|(?<=to \d\d) ?$)')
_LOCAL_MONTHS = {local: name for name, locals_ in {
    'jan': 'जनवरी janwari ஜனவரி', 'feb': 'फरवरी फ़रवरी farwari பிப்ரவரி', 'mar': 'मार्च மார்ச்', 'apr': 'अप्रैल ஏப்ரல்', 'may': 'मई மே',
    'jun': 'जून ஜூன்', 'jul': 'जुलाई ஜூலை', 'aug': 'अगस्त ஆகஸ்ட்', 'sep': 'सितंबर सितम्बर செப்டம்பர்', 'oct': 'अक्टूबर अक्तूबर அக்டோபர்',
    'nov': 'नवंबर नवम्बर நவம்பர்', 'dec': 'दिसंबर दिसम्बर டிசம்பர்'}.items() for local in unicodedata.normalize('NFKC', locals_).split()}
_LOCAL_MONTH = re.compile(r'(?<!\w)(' + '|'.join(_LOCAL_MONTHS) + r')(?!\w)')


def has_term(text: str, term: str) -> bool:
    term = unicodedata.normalize('NFKC', term)
    # Tamil adds case endings to the word itself, so only its start is anchored.
    ending = '' if '\u0b80' <= term[-1] <= '\u0bff' else r'(?!\w)'
    return bool(re.search(r'(?<!\w)' + re.escape(term) + ending, text))


_BEFORE_NOON = re.compile(r'\b(?:before|by|till|until) (?:noon|lunch(?: time)?)\b|\b(?:dopahar|dophar|dopeher) (?:se )?pehle\b'
                          r'|दोपहर (?:से |के )?पहले|மதிய\S* முன்')


_TYPED = ('tomorrow', 'morning', 'afternoon', 'evening', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday', 'dopahar', 'subah')


def _one_slip(word, target):
    """One letter missing, extra, wrong or swapped."""
    if abs(len(word) - len(target)) > 1 or word[0] != target[0]:
        return False
    start = next((i for i, (a, b) in enumerate(zip(word, target)) if a != b), min(len(word), len(target)))
    left, right = word[start:], target[start:]
    return left[1:] == right[1:] or left[1:] == right or left == right[1:] or left[:2] == right[:2][::-1] and left[2:] == right[2:]


def fix_typing(text: str) -> str:
    """Correct one slip in the English words for days and times. Shorter words are left alone, since they may be names."""
    return re.sub(r"(?<![\w'])[a-z]{6,10}(?![\w'])", lambda match: next(
        (word for word in _TYPED if len(word) > 5 and match[0] != word and _one_slip(match[0], word)), match[0]), text)


_HOURS = {unicodedata.normalize('NFKC', word): number for number, words in enumerate((
    'एक ek ஒரு one', 'दो do இரண்டு two', 'तीन teen மூன்று three', 'चार char நான்கு four', 'पांच पाँच paanch panch ஐந்து five', 'छह छः छै chhe chhah che ஆறு six',
    'सात saat ஏழு seven', 'आठ aath எட்டு eight', 'नौ nau ஒன்பது nine', 'दस das பத்து ten', 'ग्यारह gyarah பதினொன்று பதினோரு eleven', 'बारह barah பன்னிரண்டு twelve'), 1)
    for word in words.split()}
_SPOKEN_HOUR = re.compile(r'(?<!\w)(' + '|'.join(sorted(map(re.escape, _HOURS), key=len, reverse=True))
                          + r")(?= (?:baje|bje|बजे|மணி|o'?clock|am|pm)(?!\w)| மணி)")


def find_slots(text: str) -> list[str]:
    text = _SPOKEN_HOUR.sub(lambda match: str(_HOURS[match[1]]), _BEFORE_NOON.sub('morning', text))
    named = [slot for slot, terms in SLOTS.items() if any(
        has_term(re.sub(r'afternoon|after noon', '~', text) if term == 'noon' else text, term) for term in terms)]
    if named:
        return named
    found = set()
    for match in _BETWEEN.finditer(text):
        first, last = (int(match[name]) for name in ('first', 'last'))
        first, last = (hour + 12 if hour < 8 else hour for hour in (first, last))
        text = text.replace(match[0], ' ')
        if first < last:  # "Between 10 and 12" ends at noon, so it is a morning.
            found |= {'morning' if hour < 12 else 'afternoon' if hour < 17 else 'evening' for hour in (first, last - 1)}
    for match in [*_CLOCK.finditer(text), *_EDGE_CLOCK.finditer(text)]:
        parts, hour = match.groupdict(), int(match['hour'])
        half = parts.get('half')
        late = half.startswith('p') if half else hour == 12 or hour < 8
        hour = hour % 12 + (12 if late else 0)
        if parts['edge'] in {'before', 'by', 'till', 'until'}:
            hour -= 1
        found.add('morning' if hour < 12 else 'afternoon' if hour < 17 else 'evening')
    return [slot for slot in SLOTS if slot in found]


def find_days(text: str) -> list[int]:
    remaining, found = text, []
    for offset in (3, 2, 1, 0):
        counted = (rf'(?:in |after )?(?<!\w){_SEVERAL[offset]} (?:days?(?: later| from now)?|din(?: baad)?|दिन(?: बाद| में)?|'
                   r'நாட்கள்? ?(?:கழித்து|பிறகு)?|நாள் கழித்து)(?!\w)') if offset else None
        hits = [term for term in sorted(DAYS[offset], key=len, reverse=True) if has_term(remaining, term)]
        relative = counted and re.search(counted, remaining) and re.search(
            r'\bin |\bafter |later|from now|baad|बाद|में|கழித்து|பிறகு', remaining)
        if hits or relative:
            found.append(offset)
        for term in hits:
            remaining = remaining.replace(term, ' ')
    return sorted(found)


def find_weekdays(text: str) -> list[int]:
    return [number for number, terms in enumerate(WEEKDAYS) if any(has_term(text, term) for term in terms)]


def find_date(text: str) -> tuple[int, int | None] | None:
    """Return (day, month). The month is None when only a day number was given."""
    found, text = set(), _LOCAL_MONTH.sub(lambda match: _LOCAL_MONTHS[match[1]], text)
    for pattern in _DATES:
        for match in pattern.finditer(text):
            parts = match.groupdict()
            month = MONTHS.index(parts['month']) + 1 if parts.get('month') else (
                int(parts['number']) if parts.get('number') else None)
            day = int(parts['day'])
            if 1 <= day <= 31 and (month is None or 1 <= month <= 12):
                found.add((day, month))
    if len(found) > 1:
        found = {item for item in found if item[1] is not None}
    return found.pop() if len(found) == 1 else None


def states_clock_time(text: str) -> bool:
    """The customer named an hour. The courier only takes whole parts of a day, and the customer must be told so."""
    return bool(_CLOCK.search(simplify(text)) or _EDGE_CLOCK.search(simplify(text)))


def has_unread_number(text: str) -> bool:
    """A short number that is neither a time nor a known date may be a day that was not understood."""
    value = re.sub(r'(?<!\d)\d{1,2} (?:in the|at|tonight)(?!\w)', ' ', _EDGE_CLOCK.sub(' ', _CLOCK.sub(' ', simplify(text))))
    return bool(re.search(r'(?<!\d)\d{1,2}(?!\d)', value)) and find_date(value) is None and not find_days(value)


def has_time_reference(text: str) -> bool:
    return bool(find_slots(text) or find_days(text) or find_weekdays(text) or find_date(text)
                or has_term(text, 'kal') or has_term(text, 'कल'))


def resolve_day(today: date, *, weekday: int | None = None, day_month: tuple[int, int | None] | None = None):
    """Turn a named day into the next matching date. The caller still applies the courier's window."""
    if day_month:
        day, month = day_month
        for step in range(0, 13):
            index = today.month - 1 + step
            year, number = today.year + index // 12, index % 12 + 1
            if month not in {None, number} or day > monthrange(year, number)[1]:
                continue
            if (candidate := date(year, number, day)) >= today:
                return candidate
        return None
    if weekday is not None:
        return today + timedelta(days=(weekday - today.weekday()) % 7)
    return None


NEUTRAL = _vocabulary(('yes', 'no', 'ok', 'okay', 'stop', 'done', 'confirm', 'confirmed', 'cancel', 'please', 'pin',
                       'upi', 'link'))


def is_neutral(text: str) -> bool:
    """Short words used in every language say nothing about which one the customer prefers."""
    value = re.sub(r'\d+', ' ', words_of(text.replace('?', ' ')))
    value = ' '.join(value.split())
    return not value or (len(value.split()) <= 3 and bool(NEUTRAL.fullmatch(value)))
