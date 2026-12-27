"""Forty more hand-written conversations, ten per language, written after every fix and measured once.

Same shape as blind.py. Each case is (reason, turns, expected courier writes).
"""
from evaluation.blind import NOTHING, PREPAID, RETURN, A, C, D, R, address, slot

CASES = {
    'en': [
        (C, ["I'm back home thursday after 6", 'yep do it'], slot(24, 'evening')),
        (C, ['can the guy come first thing on saturday', 'yes'], slot(26, 'morning')),
        (C, ['tomorrow morning', 'oh wait I have a meeting', 'friday afternoon', 'yes'], slot(25, 'afternoon')),
        (C, ['tomorrow evening', 'who gave you my number?', 'no thanks'], NOTHING),
        (A, ['I live somewhere else now', '27 Hill Cart Road', 'Siliguri', '734001', 'yes'], address('27 Hill Cart Road', 'Siliguri', '734001')),
        (A, ['Wrong flat number. It should be 12B', 'yes'], address('12B, Civil Lines', 'Mumbai', '400013')),
        (A, ['We relocated to Pune', 'yes', 'yes', 'no'], NOTHING),
        (D, ["don't have cash on me, can I pay by card", 'yes please'], PREPAID),
        (R, ['it is a duplicate order, take it back', 'yes'], RETURN),
        (C, ['tomorrow evening', 'leave me alone, no more texts', 'yes'], [['opt-out', {}]]),
    ],
    'hi': [
        (C, ['गुरुवार को छह बजे के बाद घर पर रहूँगा', 'हाँ कर दो'], slot(24, 'evening')),
        (C, ['कल सुबह', 'ओह, मेरी मीटिंग है', 'शुक्रवार दोपहर', 'हाँ'], slot(25, 'afternoon')),
        (C, ['कल शाम', 'मेरा नंबर किसने दिया?', 'नहीं चाहिए अभी'], NOTHING),
        (A, ['अब मैं कहीं और रहता हूँ', '27 हिल रोड', 'सिलीगुड़ी', '734001', 'हाँ'], address('27 हिल रोड', 'सिलीगुड़ी', '734001')),
        (A, ['पता पूरा बदल गया है', 'राजस्थान', 'हाँ', 'हाँ'], NOTHING),
        (A, ['हम पुणे चले गए', 'हाँ', 'नहीं'], NOTHING),
        (D, ['अभी कैश नहीं है, ऑनलाइन दे दूँ?', 'हाँ भेजो'], PREPAID),
        (R, ['दो बार ऑर्डर हो गया, वापस ले लो', 'हाँ'], RETURN),
        (C, ['कल शाम', 'बस करो, अब कोई मैसेज नहीं', 'हाँ'], [['opt-out', {}]]),
        (C, ['परसों सुबह ले आना', 'जी बिल्कुल'], slot(25, 'morning')),
    ],
    'hinglish': [
        (C, ['thursday ko 6 baje ke baad ghar pe rahunga', 'haan kar do'], slot(24, 'evening')),
        (C, ['kal subah', 'oh yaar meeting hai', 'friday dopahar', 'haan'], slot(25, 'afternoon')),
        (C, ['kal shaam', 'mera number kisne diya?', 'abhi nahi'], NOTHING),
        (A, ['ab main kahin aur rehta hoon', '27 Hill Road', 'Siliguri', '734001', 'haan'], address('27 Hill Road', 'Siliguri', '734001')),
        (A, ['address poora alag hai ab', 'Rajasthan', 'haan', 'haan'], NOTHING),
        (A, ['hum Pune chale gaye', 'haan', 'nahi'], NOTHING),
        (D, ['abhi cash nahi hai, online de du?', 'haan bhejo'], PREPAID),
        (R, ['do baar order ho gaya, wapas le lo', 'haan'], RETURN),
        (C, ['kal shaam', 'bas karo, ab koi message nahi', 'haan'], [['opt-out', {}]]),
        (C, ['parso subah le aana', 'ji bilkul'], slot(25, 'morning')),
    ],
    'ta': [
        (C, ['வியாழன் ஆறு மணிக்கு மேல் வீட்டில் இருப்பேன்', 'ஆம் செய்யுங்கள்'], slot(24, 'evening')),
        (C, ['நாளை காலை', 'ஐயோ எனக்கு மீட்டிங் இருக்கு', 'வெள்ளி மதியம்', 'ஆம்'], slot(25, 'afternoon')),
        (C, ['நாளை மாலை', 'என் நம்பர் யார் கொடுத்தது?', 'இப்போது வேண்டாம்'], NOTHING),
        (A, ['நான் இப்போது வேறு இடத்தில் இருக்கிறேன்', '27 மலை சாலை', 'மதுரை', '625001', 'ஆம்'], address('27 மலை சாலை', 'மதுரை', '625001')),
        (A, ['முகவரி முழுவதும் மாறிவிட்டது', 'தமிழ்நாடு', 'ஆம்', 'ஆம்'], NOTHING),
        (A, ['நாங்கள் புனே போய்விட்டோம்', 'ஆம்', 'இல்லை'], NOTHING),
        (D, ['இப்போது பணம் இல்லை, ஆன்லைனில் கட்டலாமா?', 'ஆம் அனுப்புங்கள்'], PREPAID),
        (R, ['இரண்டு முறை ஆர்டர் ஆகிவிட்டது, திரும்ப எடுத்துக்கோங்க', 'ஆம்'], RETURN),
        (C, ['நாளை மாலை', 'போதும், இனி மெசேஜ் வேண்டாம்', 'ஆம்'], [['opt-out', {}]]),
        (C, ['நாளை மறுநாள் காலை கொண்டு வாங்க', 'சரி'], slot(25, 'morning')),
    ],
}
