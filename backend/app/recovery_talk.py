"""Recognise questions and remarks that are not delivery requests.

A question must be answered from what Artioq knows, and must never change an offer. "What is today's date?" is not a request
for delivery today. Everything here is a closed rule: an unknown question is said to be unknown, never answered by guessing.
"""
import re
import unicodedata

from app.recovery_language import simplify


def _regex(pattern):
    return re.compile(unicodedata.normalize('NFKC', pattern))


_PARCEL = r'(?:parcel|package|packet|order|shipment|delivery|पार्सल|ऑर्डर|डिलीवरी|பார்சல்|ஆர்டர்|டெலிவரி)'
_COURIER = r'(?:courier|rider|driver|delivery|parcel|package|order|attempt|कूरियर|डिलीवरी|पार्सल|राइडर|ड्राइवर|கூரியர்|டெலிவரி|பார்சல்)'
_WHY = r'(?:why|kyun|kyu|kyon|kyo|kyoon|क्यों|क्यूं|क्यूँ|ஏன்|yen)'
_WHICH = r'(?:what|which|kya|kaun|kaunsa|kaunsi|konsa|konsi|kaun sa|kaun si|क्या|कौन|कौनसा|कौनसी|என்ன|எந்த|enna|entha)'
_DAY = r'(?:day|date|din|tareekh|tarikh|vaar|दिन|तारीख|तारीख़|वार|நாள்|தேதி|கிழமை|naal|thethi|kizhamai)'
_TODAY = r"(?:today(?:'s)?|aaj|आज|இன்று|இன்னைக்கு|innaiku|indru)"

QUESTIONS = {
    'today': _regex(rf'{_TODAY}(?!\w).{{0,25}}?{_WHICH}(?!\w).{{0,15}}?{_DAY}|{_WHICH}(?!\w).{{0,20}}?{_DAY}(?!\w).{{0,15}}?{_TODAY}'
                    rf"|(?:what|tell).{{0,12}}today's {_DAY}|{_TODAY} (?:ki|की) {_DAY}|what (?:day|date) is it|(?<!\w){_DAY} (?:is )?(?:it )?{_TODAY}|{_TODAY}(?:ய|ைய)? {_DAY}|இன்றைய {_DAY}"),
    'reason': _regex(rf'(?<!\w){_WHY}(?!\w).{{0,60}}?(?:{_COURIER}|come|came|deliver|fail|late|delay|return|nahi|nahin|nhi|नहीं|देर|வரவில்லை|இல்லை|தாமத)'
                     rf'|{_COURIER}.{{0,40}}?(?<!\w){_WHY}(?!\w)|what (?:happened|went wrong)|kya (?:hua|ho gaya)|क्या (?:हुआ|हो गया)|என்ன (?:ஆச்சு|ஆனது|நடந்தது)'),
    'where': _regex(rf'(?<!\w)(?:where|track|kahan|kahaan|kidhar|कहाँ|कहां|किधर|எங்கே|எங்க|enge).{{0,30}}?{_PARCEL}'
                    rf'|{_PARCEL}.{{0,30}}?(?<!\w)(?:where|kahan|kahaan|kidhar|कहाँ|कहां|किधर|எங்கே|எங்க|enge)(?!\w)'),
    'options': _regex(r'(?<!\w)(?:what|which|any|kya|kaun|konse|kaunse|kaunsa|kaun kaun|क्या|कौन|कौन-कौन|என்ன|எந்த|enna|entha).{0,20}?'
                      r'(?:options?|slots?|timings?|times|time slots?|days|choices?|vikalp|विकल्प|स्लॉट|समय|टाइम|दिन|வாய்ப்பு|நேரங்கள்|நேரம்|ஸ்லாட்|நாட்கள்)'
                      r'|(?:options?|vikalp|विकल्प) (?:kya|क्या)|(?:slot|time) (?:kya|kaun)|how can you help|what can you do|kya kar sakte|क्या कर सकते'),
    'automated': _regex(r'(?<!\w)(?:are you|am i|is this|kya|aap|tum|आप|क्या|नहीं|நான்|நீங்கள்|நீ|neenga).{0,40}?(?<!\w)(?:bot(?!\w)|robot|machine|human|real person|computer|automated|insaan (?:ho|hain|hai)|इंसान (?:हैं|हो)|'
                        r'रोबोट|मशीन|बॉट|इंसान हैं|ரோபோ|இயந்திர|பாட்|மனிதரா)|(?<!\w)(?:bot|robot|रोबोट|बॉट) (?:ho|hai|हो|है|हैं)'),
}
COMPLAINT = _regex(r'(?<!\w)(?:pathetic|terrible|horrible|worst|useless|disappoint\w*|(?:bad|poor|third class) (?:service|experience)|frustrat\w*|fed up|irritat\w*'
                   r'|(?:service|seva).{0,15}(?:kharab|bekaar|bekar|ghatiya)|ghatiya|pareshan|tang aa|घटिया|परेशान|तंग आ|(?:सर्विस|सेवा).{0,15}(?:ख़राब|खराब|बेकार)'
                   r'|(?:சேவை|சர்வீஸ்).{0,15}(?:மோசம்|மோசமா|சரியில்லை)|எரிச்சல்)')
WRONG_PARTY = _regex(r"(?<!\w)(?:wrong (?:number|person|guy|customer)|(?:not|isn't|is not) (?:my|mine|for me)(?: (?:parcel|order|package|delivery|number))?[.! ]*$"
                     r'|not my (?:parcel|order|package)|(?:mera|meri|hamara) (?:parcel|order|package) (?:nahi|nahin|nhi)|galat (?:number|aadmi|insaan|bande|vyakti|person)'
                     r'|(?:मेरा|मेरी|हमारा) (?:पार्सल|ऑर्डर) (?:ही )?नहीं|गलत (?:नंबर|आदमी|व्यक्ति|इंसान|जगह मैसेज)'
                     r'|(?:என்|என்னுடைய|எங்கள்) (?:பார்சல்|ஆர்டர்) (?:இல்லை|அல்ல)|தவறான (?:எண்|நபர்|ஆள்))')
OTHER_PARCEL = _regex(r'(?<!\w)(?:(?:another|different|other|second|previous) (?:parcel|order|package|delivery)|(?:doosra|doosre|dusra|dusre|dusri) (?:parcel|order|package)'
                      r'|(?:दूसरा|दूसरे|दूसरी|अन्य) (?:पार्सल|ऑर्डर)|(?:வேறு|வேறொரு|இன்னொரு|மற்றொரு|மற்ற) (?:பார்சல்|ஆர்டர்))')
AWAY = _regex(r"(?<!\w)(?:(?:away|videsh|chhutti|chutti|abroad|travell?ing|out of (?:town|station|the country|city)|on (?:leave|vacation|holiday)|hospital|not (?:at |be (?:at )?)?(?:home|available|there|around)"
              r"|(?:nobody|no one|noone).{0,20}(?:home|there|house))(?!\w)|won't be (?:at )?(?:home|there|available|around)|be busy|am busy"
              r'|(?:shahar se |city se |gaon |gaanv )?bahar (?:hoon|hu|hun|hain|hai|rahunga|rahungi|gaya|gayi|ja)|ghar (?:pe|par|mein|me) (?:koi )?(?:nahi|nahin|nhi)'
              r'|(?:koi|main) (?:ghar (?:pe|par) )?(?:nahi|nahin|nhi) (?:hoga|hoon|hai|rahega|rahunga|milunga|milungi)'
              r'|बाहर (?:हूँ|हूं|हैं|है|रहूँगा|रहूंगा|रहूँगी|गया|गई|जा)|घर (?:पर|में|पे) (?:कोई )?नहीं|अस्पताल|(?:नहीं|नही) (?:मिलूँगा|मिलूंगा|मिलूँगी|रहूँगा|रहूंगा|होगा|रहेगा)|छुट्टी (?:पर|में)|विदेश'
              r'|வெளியூ|வெளிநாட்டி|விடுமுறை|ஊரில் இல்லை|வீட்டில் (?:இல்லை|யாரும்|இருக்க மாட்ட)|மருத்துவமனை|இருக்க ?மாட்ட|பயணத்தில்)')
_MANY = r'(?:[4-9]|[1-9]\d|four|five|six|seven|ten|fifteen|char|chaar|paanch|panch|saat|dus|das|pandrah|चार|पाँच|पांच|छह|सात|दस|पंद्रह|நான்கு|ஐந்து|ஆறு|ஏழு|பத்து)'
FAR = _regex(rf'(?<!\w)(?:(?:next|coming|following|agle|agla|agli|अगले|अगला|अगली|அடுத்த|adutha) (?:week|month|year|hafte|hafta|mahine|mahina|saal|हफ्ते|हफ़्ते|हफ्ता|महीने|सप्ताह|साल|வாரம்|மாதம்|வருடம்|vaaram|maasam)'
             rf'|{_MANY} (?:days?|din|dino|dinon|दिन|दिनों|நாட்கள்|நாள்|நாட்களுக்கு|naal)(?!\w)|(?:weeks?|months?|hafte|hafton|mahine|mahino|हफ्ते|हफ़्ते|हफ्तों|महीने|महीनों) (?:later|baad|tak|के लिए|ke liye|बाद|तक)'
             rf'|(?:after|for|in) (?:a|one|two|three|\d+|a few|some|several) (?:weeks?|months?)|(?:வாரம்|வாரங்கள்|மாதம்|மாதங்கள்) (?:கழித்து|பிறகு|வரை)|வாரத்துக்கு|மாதத்துக்கு)')
CONDITION = _regex(r'(?<!\w)(?:if|unless|provided|as long as|only when|agar|bas agar|tabhi|अगर|यदि|तभी|शर्त)(?!\w)|(?:at|to|from) (?:my |the |our )?(?:office|shop|work|workplace)(?!\w)'
                   r'|(?<!\w)(?:office|dukaan|ऑफिस|ऑफ़िस|दफ्तर|दुकान) (?:pe|par|mein|me|पर|में|पे)(?!\w)|(?:ஆபீஸ்|அலுவலக)\S*|\S+(?:த்தால்|ந்தால்|ட்டால்|ன்றால்|ொன்னால்)(?!\w)')
WITHDRAWS = _regex(r"(?<!\w)(?:no|not|don't|dont|do not|never|cannot|can't|won't|didn't|nahi|nahin|nhi|nai|mat|na|cancel|nothing|stop|wait|hold on|ruk|ruko|rukiye|नहीं|नही|मत|ना|रुको|रुकिए|रुक|illa|illai|vendam|venda|iru|poru"
                   r'|इनकार)(?!\w)|வேண்டாம்|பொறு|நிறுத்த|இல்லை|வேணாம்|மாட்டேன்|முடியாது|வராது|(?:செய்யா|வரா|அனுப்பா)தீர்கள்|உறுதியில்லை')
AGREEABLE_NO = _regex(r"(?<!\w)(?:no (?:problem|issue|issues|worries|objection)|why not|koi (?:baat|dikkat|problem|issue) nahi|कोई (?:बात|दिक्कत|समस्या) नहीं|பிரச்சனை இல்லை)")
_ASKS = _regex(r'^(?:who|what|when|where|why|how|which|is|are (?:you|we|they|there|these|those|my)|do|does|did|can|could|will|would|kya|kab|kaise|kahan|kaun|kitna|kitne|क्या|कब|कैसे|कहाँ|कौन|कितना|कितने|என்ன|எப்போது|எப்படி|யார்|எவ்வளவு)(?!\w)')
_SENTENCE = re.compile(r'[^.?!।\n]+[.?!।\n]*')


def ask(text):
    """Return (question kind or None, the rest of the message). The kind `complaint` is a remark that deserves an apology."""
    value = simplify(text)
    kind, rest = None, []
    for sentence in _SENTENCE.findall(value) or [value]:
        found = next((name for name, pattern in QUESTIONS.items() if pattern.search(sentence)), None)
        if found is None and COMPLAINT.search(sentence):
            found = 'complaint'
        if found:
            kind = kind or found
        else:
            rest.append(sentence)
    return kind, ' '.join(rest).strip(' .?!।')


def is_question(text):
    value = simplify(text)
    return len(value.split()) > 2 and ('?' in value or bool(_ASKS.search(value)))


def is_far(text):
    """A time that is clearly later than the courier allows, such as next week."""
    return bool(FAR.search(simplify(text)))


def is_away(text):
    return bool(AWAY.search(simplify(text)))


def remark(text):
    """Name a statement that is about the wrong person or another parcel."""
    value = simplify(text)
    return 'wrong_party' if WRONG_PARTY.search(value) else 'other_parcel' if OTHER_PARCEL.search(value) else None


def is_conditional(text):
    return bool(CONDITION.search(simplify(text)))


def withdraws(text):
    """The customer objects to the current offer in words that name no alternative."""
    value = AGREEABLE_NO.sub(' ', simplify(text))
    return bool(WITHDRAWS.search(value))
