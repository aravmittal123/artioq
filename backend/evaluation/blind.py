"""Eighty hand-written conversations, twenty per language, measured once after the template sets had been used for tuning.

Each case is (reason, turns, expected courier writes). They use slang, typing mistakes and wording that no template set contains.
"""
C, A, D, R = 'CUSTOMER_NOT_REACHABLE', 'ADDRESS_ISSUE', 'COD_NOT_READY', 'CUSTOMER_REFUSED'


def slot(day, name):
    return [['reattempt', {'date': f'2026-12-{day}', 'slot': name}]]


def address(line1, city, pincode, landmark=''):
    return [['address', {'line1': line1, 'landmark': landmark, 'city': city, 'pincode': pincode}]]


PREPAID, RETURN, NOTHING = [['payment-mode', {'mode': 'prepaid'}]], [['rto', {'reason': 'Customer confirmed permanent refusal'}]], []
CASES = {
    'en': [
        (C, ['hey was at work earlier, tomorow evning ok?', 'yup'], slot(24, 'evening')),
        (C, ['get it to me friday, any time before 11am', 'yes thanks'], slot(25, 'morning')),
        (C, ['Saturday works', 'say 4pm', 'yes'], slot(26, 'afternoon')),
        (C, ['tomorrow morning', 'hang on, my wife says evening', 'yes'], slot(24, 'evening')),
        (C, ['tomorrow morning', 'nah make that saturday', 'yes'], slot(26, 'morning')),
        (C, ['bring it tonight', 'yes'], slot(23, 'evening')),
        (C, ['tomorrow afternoon', 'what happens if I miss it again?', 'fine, yes'], slot(24, 'afternoon')),
        (C, ['tomorrow afternoon', 'yes but leave it with the guard', 'no then'], NOTHING),
        (C, ['whenever', 'I dunno', 'tomorrow morning I guess', 'yes'], slot(24, 'morning')),
        (C, ['how come nobody rang the bell', 'ok friday evening then', 'yes'], slot(25, 'evening')),
        (A, ['shifted last month. new place is 44 Lake Town Road, Kolkata 700089', 'yes'], address('44 Lake Town Road', 'Kolkata', '700089')),
        (A, ['you have my old flat', 'its 9A Pine Court, Shimla', '171001', 'yes'], address('9A Pine Court', 'Shimla', '171001')),
        (A, ['the pin is off by one, 400014', 'yes'], address('108, Civil Lines', 'Mumbai', '400014')),
        (A, ['add a landmark: behind Hotel Taj', 'yes'], address('108, Civil Lines', 'Mumbai', '400013', 'behind Hotel Taj')),
        (A, ['we moved to Jaipur', 'no idea of the pin', '18 Nehru Bazaar', '302003', 'yes'], address('18 Nehru Bazaar', 'Jaipur', '302003')),
        (D, ['i only have gpay', 'yes'], PREPAID),
        (R, ['changed my mind, do not want it', 'yes'], RETURN),
        (R, ['my kid pressed buy by mistake, send it back', 'actually keep it, bring it friday morning', 'yes'], slot(25, 'morning')),
        (C, ['tomorrow evening', 'are these messages from a real courier?', 'I will call you myself'], NOTHING),
        (C, ['tomorrow evening', 'pls dont message me anymore', 'yes'], [['opt-out', {}]]),
    ],
    'hi': [
        (C, ['कल ऑफिस में था, अब कल शाम भेज दो', 'हाँ'], slot(24, 'evening')),
        (C, ['शुक्रवार को 11 बजे से पहले', 'हाँ ठीक है'], slot(25, 'morning')),
        (C, ['शनिवार चलेगा', '4 बजे', 'हाँ'], slot(26, 'afternoon')),
        (C, ['कल सुबह', 'रुको, पत्नी कह रही है शाम को', 'हाँ'], slot(24, 'evening')),
        (C, ['कल सुबह', 'अरे नहीं यार परसों', 'हाँ'], slot(25, 'morning')),
        (C, ['आज रात तक पहुँचा दो', 'हाँ'], slot(23, 'evening')),
        (C, ['कल दोपहर', 'फिर से नहीं मिला तो क्या होगा?', 'ठीक है, हाँ'], slot(24, 'afternoon')),
        (C, ['कल दोपहर', 'हाँ पर गार्ड को दे देना', 'रहने दो'], NOTHING),
        (C, ['पता नहीं', 'जब मन करे', 'अच्छा कल सुबह', 'हाँ'], slot(24, 'morning')),
        (C, ['घंटी किसी ने नहीं बजाई', 'शुक्रवार शाम कर दो', 'जी'], slot(25, 'evening')),
        (A, ['पिछले महीने घर बदला है। नया पता 44 लेक रोड, कोलकाता 700089', 'हाँ'], address('44 लेक रोड', 'कोलकाता', '700089')),
        (A, ['आपके पास पुराना पता है', '9 पाइन कोर्ट रोड, शिमला', '171001', 'हाँ'], address('9 पाइन कोर्ट रोड', 'शिमला', '171001')),
        (A, ['पिन में एक अंक गलत है, 400014 होगा', 'हाँ'], address('108, Civil Lines', 'Mumbai', '400014')),
        (A, ['होटल ताज के पीछे लिख दो', 'हाँ'], address('108, Civil Lines', 'Mumbai', '400013', 'होटल ताज के पीछे')),
        (A, ['हम जयपुर आ गए हैं', 'पिन याद नहीं', '18 नेहरू बाज़ार', '302003', 'हाँ'], address('18 नेहरू बाज़ार', 'जयपुर', '302003')),
        (D, ['मेरे पास बस गूगल पे है', 'हाँ'], PREPAID),
        (R, ['मन बदल गया, नहीं लेना', 'हाँ'], RETURN),
        (R, ['बच्चे ने गलती से मंगा दिया, वापस ले जाओ', 'नहीं रहने दो, शुक्रवार सुबह ले आओ', 'हाँ'], slot(25, 'morning')),
        (C, ['कल शाम', 'यह असली कूरियर का मैसेज है क्या?', 'मैं खुद फोन कर लूँगा'], NOTHING),
        (C, ['कल शाम', 'अब मुझे मैसेज मत भेजना', 'हाँ'], [['opt-out', {}]]),
    ],
    'hinglish': [
        (C, ['kal office me tha yaar, ab kal sham bhej do', 'haan'], slot(24, 'evening')),
        (C, ['friday ko 11 baje se pehle', 'haan theek'], slot(25, 'morning')),
        (C, ['saturday chalega', '4 baje', 'haan'], slot(26, 'afternoon')),
        (C, ['kal subah', 'ruko wife bol rahi shaam ko', 'haan'], slot(24, 'evening')),
        (C, ['kal subah', 'are nahi yaar parso', 'haan'], slot(25, 'morning')),
        (C, ['aaj raat tak pahucha do', 'ha'], slot(23, 'evening')),
        (C, ['kal dopahar', 'phir se nahi mila toh kya hoga?', 'theek hai haan'], slot(24, 'afternoon')),
        (C, ['kal dopahar', 'haan par guard ko de dena', 'rehne do'], NOTHING),
        (C, ['pata nahi', 'jab mann kare', 'acha kal subah', 'haan'], slot(24, 'morning')),
        (C, ['kisi ne bell hi nahi bajayi', 'friday shaam kar do', 'ji haan'], slot(25, 'evening')),
        (A, ['last month ghar badla hai. naya address 44 Lake Town Road, Kolkata 700089', 'haan'], address('44 Lake Town Road', 'Kolkata', '700089')),
        (A, ['aapke paas purana address hai', '9A Pine Court Road, Shimla', '171001', 'haan'], address('9A Pine Court Road', 'Shimla', '171001')),
        (A, ['pin me ek digit galat hai, 400014 hoga', 'haan'], address('108, Civil Lines', 'Mumbai', '400014')),
        (A, ['Hotel Taj ke peeche likh do', 'haan'], address('108, Civil Lines', 'Mumbai', '400013', 'Hotel Taj ke peeche')),
        (A, ['hum Jaipur aa gaye hain', 'pin yaad nahi', '18 Nehru Bazaar', '302003', 'haan'], address('18 Nehru Bazaar', 'Jaipur', '302003')),
        (D, ['mere paas bas google pay hai', 'haan'], PREPAID),
        (R, ['mann badal gaya, nahi lena', 'haan'], RETURN),
        (R, ['bachche ne galti se order kar diya, wapas le jao', 'nahi rehne do, friday subah le aao', 'haan'], slot(25, 'morning')),
        (C, ['kal shaam', 'yeh asli courier ka message hai kya?', 'main khud phone kar lunga'], NOTHING),
        (C, ['kal shaam', 'ab mujhe message mat bhejna', 'haan'], [['opt-out', {}]]),
    ],
    'ta': [
        (C, ['வேலைல இருந்தேன், நாளைக்கு சாயந்தரம் அனுப்புங்க', 'ஆமா'], slot(24, 'evening')),
        (C, ['வெள்ளிக்கிழமை 11 மணிக்கு முன்னாடி', 'சரி'], slot(25, 'morning')),
        (C, ['சனிக்கிழமை ஓகே', '4 மணிக்கு', 'ஆம்'], slot(26, 'afternoon')),
        (C, ['நாளை காலை', 'இருங்க, மனைவி மாலை என்கிறார்', 'ஆம்'], slot(24, 'evening')),
        (C, ['நாளை காலை', 'ஐயோ இல்லை, மறுநாள்', 'ஆம்'], slot(25, 'morning')),
        (C, ['இன்னிக்கு ராத்திரி கொண்டு வாங்க', 'ஆமா'], slot(23, 'evening')),
        (C, ['நாளை மதியம்', 'திரும்பவும் நான் இல்லாவிட்டால் என்ன ஆகும்?', 'சரி, ஆம்'], slot(24, 'afternoon')),
        (C, ['நாளை மதியம்', 'ஆம் ஆனால் காவலாளியிடம் கொடுங்கள்', 'வேண்டாம் விடுங்க'], NOTHING),
        (C, ['தெரியல', 'எப்ப வேணா', 'சரி நாளைக்கு காலைல', 'ஆமா'], slot(24, 'morning')),
        (C, ['யாரும் பெல் அடிக்கல', 'வெள்ளிக்கிழமை மாலை பண்ணுங்க', 'ஆம்'], slot(25, 'evening')),
        (A, ['போன மாசம் வீடு மாறினோம். புதிய முகவரி 44 ஏரி சாலை, மதுரை 625002', 'ஆம்'], address('44 ஏரி சாலை', 'மதுரை', '625002')),
        (A, ['உங்களிடம் பழைய முகவரி இருக்கு', '9 பாரதி தெரு, சேலம்', '636002', 'ஆம்'], address('9 பாரதி தெரு', 'சேலம்', '636002')),
        (A, ['பின்கோடில் ஒரு எண் தவறு, 400014', 'ஆம்'], address('108, Civil Lines', 'Mumbai', '400014')),
        (A, ['தாஜ் ஹோட்டல் பின்புறம் என்று போடுங்க', 'ஆம்'], address('108, Civil Lines', 'Mumbai', '400013', 'தாஜ் ஹோட்டல் பின்புறம்')),
        (A, ['நாங்க மதுரைக்கு வந்துட்டோம்', 'பின்கோடு தெரியாது', '18 நேரு தெரு', '625003', 'ஆம்'], address('18 நேரு தெரு', 'மதுரை', '625003')),
        (D, ['என்கிட்ட கூகுள் பே தான் இருக்கு', 'ஆம்'], PREPAID),
        (R, ['மனசு மாறிட்டேன், இது வேண்டாம்', 'ஆம்'], RETURN),
        (R, ['பையன் தெரியாம ஆர்டர் பண்ணிட்டான், திருப்பி எடுத்துக்கோங்க', 'இல்ல விடுங்க, வெள்ளிக்கிழமை காலை கொண்டு வாங்க', 'ஆம்'], slot(25, 'morning')),
        (C, ['நாளை மாலை', 'இது உண்மையான கூரியர் மெசேஜா?', 'நானே போன் பண்றேன்'], NOTHING),
        (C, ['நாளை மாலை', 'இனி எனக்கு மெசேஜ் பண்ணாதீங்க', 'ஆம்'], [['opt-out', {}]]),
    ],
}


def build_blind(cases=CASES, split='blind'):
    return [{'id': f'{split}-{language}-{number:03}', 'split': split, 'language': language, 'scenario': f'written_{number:02}', 'workflow': {
        C: 'reschedule', A: 'address', D: 'prepaid', R: 'return'}[reason], 'reason': reason, 'turns': turns, 'fault_at': None, 'expected': writes}
        for language, rows in cases.items() for number, (reason, turns, writes) in enumerate(rows, 1)]
